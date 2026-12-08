#!/usr/bin/env python3
"""准备和独立审计8.149米静态粉尘实验；不参与定位解算。"""
import argparse
import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import zipfile
import numpy as np


def save(path, value):
    """写入严格JSON；输入路径与数据；无返回值。"""
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def rotation(pose):
    """构造姿态矩阵；输入六维位姿；返回三维矩阵。"""
    r,p,y = pose[3:]
    rx = np.array([[1,0,0],[0,math.cos(r),-math.sin(r)],[0,math.sin(r),math.cos(r)]])
    ry = np.array([[math.cos(p),0,math.sin(p)],[0,1,0],[-math.sin(p),0,math.cos(p)]])
    rz = np.array([[math.cos(y),-math.sin(y),0],[math.sin(y),math.cos(y),0],[0,0,1]])
    return rz@ry@rx


def pose(element):
    """读取六维SDF位姿；输入元素；返回数组。"""
    return np.fromstring(element.findtext('pose','0 0 0 0 0 0'),sep=' ')


def geometry(root, tree):
    """检查本次固定设备包络与巷道三角网格；输入源码及SDF；返回审计。"""
    from acceptance_check import intersects
    sys.path.insert(0,str(root/'scenarios/coal_face_v1/tools'))
    from measure_clearance import collision_triangles
    models = root/'scenarios/coal_face_v1/models'
    local = collision_triangles(models/'subt_tunnel_tile_5', models)
    wall_sets = []
    for inc in tree.findall('.//world/include'):
        if 'subt_tunnel_tile_5' in inc.findtext('uri',''):
            ip = pose(inc)
            wall_sets.append(local@rotation(ip).T + ip[:3])
    if len(wall_sets) != 10:
        raise RuntimeError('巷道块数量与预期不同')
    walls = np.concatenate(wall_sets)
    boxes = []
    for name in ['ebz200h','ts16_station','backsight']:
        model = tree.find(f".//world/model[@name='{name}']")
        mp = pose(model)
        for link in model.findall('link'):
            lp = pose(link)
            for part in list(link.findall('visual'))+list(link.findall('collision')):
                pp = pose(part)
                g = part.find('geometry')
                if g.find('box') is not None:
                    half = np.fromstring(g.findtext('box/size'),sep=' ')/2
                elif g.find('sphere') is not None:
                    half = np.repeat(float(g.findtext('sphere/radius')),3)
                elif g.find('cylinder') is not None:
                    half = np.array([float(g.findtext('cylinder/radius'))]*2+[float(g.findtext('cylinder/length'))/2])
                else:
                    raise RuntimeError('未知设备几何，不能跳过')
                transform = rotation(mp)@rotation(lp)
                center = mp[:3]+rotation(mp)@lp[:3]+transform@pp[:3]
                half = np.abs(transform@rotation(pp))@half
                boxes.append((name+'/'+link.get('name')+'/'+part.tag+'/'+part.get('name'),center,half,name))
    records, overlaps = [], []
    for i,(name,center,half,group) in enumerate(boxes):
        lo,hi = center-half,center+half
        if abs(lo[2])<.001:
            lo[2]=.0011
        records.append({'name':name,'wall_triangles':intersects(walls,(lo+hi)/2,(hi-lo)/2)})
        for n2,c2,h2,g2 in boxes[i+1:]:
            if group!=g2 and np.all(np.minimum(center+half,c2+h2)-np.maximum(center-half,c2-h2)>1e-7):
                overlaps.append([name,n2])
    return {'passed':not overlaps and all(r['wall_triangles']==0 for r in records),
            'boxes':records,'cross_object_overlaps':overlaps,
            'scope':'本次静态位姿的设备外观及碰撞保守包络；同设备装配不判为干涉；地面接触采用原检查容差'}


def prepare(root, out, archive):
    """生成三组配置并验证源包和几何；输入源码输出目录及原ZIP；无返回值。"""
    out.mkdir(parents=True, exist_ok=False)
    upstream = root.parents[1]/'lidar_dist/lidar_v2/upstream'
    with zipfile.ZipFile(archive) as z:
        integrity = {n: {'same':z.read(n)==(upstream/n).read_bytes(),
                         'sha256':hashlib.sha256(z.read(n)).hexdigest()} for n in z.namelist() if not n.endswith('/')}
    save(out/'upstream_integrity.json',integrity)
    if not all(v['same'] for v in integrity.values()):
        raise RuntimeError('部署上游文件与原ZIP不同')
    tree = ET.parse(root/'worlds/heading_overview.sdf')
    world = tree.getroot().find('world')
    machine = world.find("model[@name='ebz200h']")
    assert machine.findtext('static')=='true'
    station = np.fromstring(machine.findtext("plugin[@name='total_station_sensor']/station"),sep=' ')
    offset = pose(machine.find("link[@name='prism_optical_center']"))[:3]
    body = pose(machine)
    assert np.allclose(body[3:],0) and body[0]==0
    target = 8.149
    dy = math.sqrt(target**2-(offset[0]-station[0])**2-(body[2]+offset[2]-station[2])**2)
    body[1] = station[1]+dy-offset[1]
    machine.find('pose').text = ' '.join(format(v,'.17g') for v in body)
    # 静态实体保持初始位置，完全移除规定运动及测试挡板。
    machine.remove(machine.find("plugin[@name='heading_motion']"))
    panel = world.find("model[@name='occlusion_panel']")
    world.remove(panel)
    sensor = machine.find("plugin[@name='total_station_sensor']")
    for key,value in [('acceptance','false'),('noise_enabled','false')]:
        item = sensor.find(key)
        if item is None:
            item=ET.SubElement(sensor,key)
        item.text=value
    cam = world.find('gui/camera/pose')
    if cam is not None:
        cp=np.fromstring(cam.text,sep=' ')
        cp[1] += body[1]-30
        cam.text=' '.join(map(str,cp))
    tree.write(out/'reference_world.sdf',encoding='unicode')
    geom = geometry(root,tree)
    save(out/'geometry_audit.json',geom)
    if not geom['passed']:
        raise RuntimeError('静态位置几何检查失败')
    save(out/'geometry.json',{'station_xyz_m':station.tolist(),'body_pose':body.tolist(),
                             'prism_offset_m':offset.tolist(),'prism_xyz_m':(body[:3]+offset).tolist(),
                             'target_range_m':target,'scope':'配置几何，实际距离待Gazebo记录验证'})
    config = json.loads((root/'config/dust/fixed.json').read_text())
    config.update(concentration_mg_m3=300,concentration_mode='fixed')
    config['policy']['allow_range_scaling']=False
    config['phi']=[.70,.15,.08,.04,.02,.006,.003,.001]
    config['psd_source']={'kind':'example','reference':'upstream/demo.py phi_fine; NOT measured'}
    for name in ['A','B','C']:
        cfg=json.loads(json.dumps(config))
        cfg['enabled']=name!='A'
        if name=='C':
            cfg['phi']=[.125]*8
            cfg['psd_source']={'kind':'placeholder','reference':'upstream default uniform 1/8; NOT measured'}
            cfg['use_upstream_default_phi']=True
        save(out/f'{name}.json',cfg)
    print(json.dumps({'output':str(out),'geometry_passed':geom['passed'],'body':body.tolist()},ensure_ascii=False))


def read_run(folder):
    """按原始整数时间戳收集消息；输入运行目录；返回逐类型字典。"""
    records={}
    for line in (folder/'stream.jsonl').read_text().splitlines():
        row=json.loads(line)
        records.setdefault(row['kind'],{}).setdefault(row['stamp_ns'],row)
    return records


def statistics(values):
    """计算有效误差统计；输入毫米误差列表；返回统计或空值。"""
    return {'n':len(values),'bias_mm':float(np.mean(values)) if values else None,
            'rmse_mm':float(np.sqrt(np.mean(np.square(values)))) if values else None,
            'max_abs_mm':max(map(abs,values)) if values else None}


def audit(root,out):
    """独立核对实际Gazebo链路与上游输出；输入源码和成果目录；无返回值。"""
    module=root.parents[1]/'lidar_dist/lidar_v2/upstream/dust_bias.py'
    spec=importlib.util.spec_from_file_location('original_reference',module)
    upstream=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(upstream)
    model=upstream.DustBiasModel(str(module.with_name('calib_params_v2.json')))
    geometry_cfg=json.loads((out/'geometry.json').read_text())
    station=np.array(geometry_cfg['station_xyz_m'])
    summary={}
    direct={}
    for name in ['A','B','C']:
        cfg=json.loads((out/f'{name}.json').read_text())
        direct_value=model.evaluate(300.,r_true=8.149,phi=None if name=='C' else cfg['phi'])
        direct[name]={k: (float(v) if np.isfinite(v) else None) if isinstance(v,(float,np.floating)) else v for k,v in direct_value.items()}
        if name=='A':
            direct[name]['note']='仅保存未启用模型的参考调用；A组实际不加粉尘'
        run=read_run(out/name)
        rows, failures, errors, ranges, residuals, body_positions = [],[],[],[],[],[]
        valid_count=0
        expected_ns=list(range(10**9,11*10**9,10**8))
        for ns in expected_ns:
            missing=[kind for kind in ['raw','observation','estimate','truth','diagnostic','body'] if ns not in run.get(kind,{})]
            if missing:
                failures.append([ns,'missing',missing])
                rows.append({'case':name,'stamp_ns':ns,'missing':','.join(missing),'valid':False})
                continue
            raw,obs,est,truth,diag,body=[run[kind][ns] for kind in ['raw','observation','estimate','truth','diagnostic','body']]
            xyz=np.array(truth['position'])
            distance=float(np.linalg.norm(xyz-station))
            expected=model.evaluate(300.,r_true=distance,phi=None if name=='C' else cfg['phi'])
            bias=0. if name=='A' else float(expected['bias_m']) if expected['status']!='no_lock' else None
            ok=name!='C'
            flags=set(diag['flags'])
            if not raw['valid'] or raw['noise'] or raw['hit'] and raw['reason']:
                failures.append([ns,'raw geometry/noise'])
            if abs(distance-8.149)>1e-8 or abs(distance-raw['ideal_range_m'])>1e-10 or abs(raw['range_m']-distance)>1e-10:
                failures.append([ns,'distance'])
            if max(abs(np.array(body['position'])-geometry_cfg['body_pose'][:3]))>1e-8:
                failures.append([ns,'body static'])
            body_positions.append(body['position'])
            if obs['valid']!=ok or est['valid']!=ok:
                failures.append([ns,'validity'])
            if truth['frame_id']!='world' or est['frame_id']!='world' or obs['frame_id']!='station':
                failures.append([ns,'frame mismatch'])
            if any(k in obs or k in est for k in ['ideal_range_m','truth','truth_position']):
                failures.append([ns,'truth leak'])
            err=None
            range_error=None
            residual=None
            if ok:
                valid_count+=1
                err=(np.array(est['position'])-xyz)*1000
                errors.append(err.tolist())
                range_error=(obs['range_m']-distance)*1000
                ranges.append(range_error)
                residual=float(max(abs((np.array(est['position'])-xyz)-bias*(xyz-station)/distance)))
                residuals.append(residual)
                if abs(obs['range_m']-(raw['range_m']+bias))>1e-10 or abs(diag['bias_m']-bias)>1e-10 or residual>1e-8:
                    failures.append([ns,'bias or radial projection'])
                if name=='A' and max(abs(err))>1e-5:
                    failures.append([ns,'baseline position'])
                if any(obs[k]!=raw[k] for k in ['azimuth_rad','elevation_rad']):
                    failures.append([ns,'angle changed'])
            else:
                if obs['reason']!='DUST_NO_LOCK' or any(obs[k] is not None for k in ['range_m','azimuth_rad','elevation_rad']) or est['position'] is not None or diag['bias_m'] is not None:
                    failures.append([ns,'invalid output'])
                if not {'PHI_PLACEHOLDER','WAVELENGTH_PLACEHOLDER','C_OUT_OF_RANGE','NO_LOCK'}.issubset(flags):
                    failures.append([ns,'upstream flags'])
            row={'case':name,'stamp_ns':ns,'time_s':ns/1e9,'frame_id':'world','missing':'','valid':obs['valid'],
                 'concentration_mg_m3':300,'dust_enabled':cfg['enabled'],'phi':json.dumps(cfg['phi']),
                 'psd_source':json.dumps(cfg['psd_source'],ensure_ascii=False),'R_truth_m':distance,'R_clean_m':raw['range_m'],
                 'bias_m':diag['bias_m'],'bias_mm':diag['bias_m']*1000 if diag['bias_m'] is not None else None,
                 'R_dust_m':obs['range_m'],'injection_mm':(obs['range_m']-raw['range_m'])*1000 if ok else None,
                 'range_error_mm':range_error,'range_error_squared_mm2':range_error**2 if ok else None,
                 'azimuth_rad':obs['azimuth_rad'],'elevation_rad':obs['elevation_rad'],
                 'clean_azimuth_rad':raw['azimuth_rad'],'clean_elevation_rad':raw['elevation_rad'],
                 'tau':diag['tau_single'],'model_status':diag['status'],'reason':obs['reason'],'flags':json.dumps(diag['flags']),
                 'radial_residual_m':residual,'position_squared_mm2':float(np.dot(err,err)) if ok else None}
            for i,a in enumerate('xyz'):
                row.update({f'truth_{a}_m':float(xyz[i]),f'estimate_{a}_m':est['position'][i] if ok else None,
                            f'error_{a}_mm':float(err[i]) if ok else None})
            rows.append(row)
        fields=list(dict.fromkeys(k for r in rows for k in r))
        with (out/name/'samples.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields)
            writer.writeheader();writer.writerows(rows)
        graph=json.loads((out/name/'graph.json').read_text())
        if graph['/total_station/observation']['publishers']!=['dust_observer']:
            failures.append(['publisher'])
        for topic in ['/prism/truth','/ground_truth','/total_station/raw_observation','/dust/diagnostic']:
            if 'station_solver' in graph[topic]['subscribers']:
                failures.append(['solver subscription',topic])
        # GUI逐采样核对数值和状态；不以截图代替日志一致性。
        gui_path=out/name/'gui/gui_stream.jsonl'
        gui_count=0
        if gui_path.exists():
            gui_errors=[]
            for line in gui_path.read_text().splitlines():
                d=json.loads(line)
                if d['kind']!='display':
                    continue
                ns=d['stamp_ns']
                obs,truth,est=[run[k][ns] for k in ['observation','truth','estimate']]
                actual_error=(np.array(est['position'])-truth['position'])*1000 if obs['valid'] else None
                if actual_error is not None:
                    gui_errors.append(actual_error)
                if d['error_mm']!=(actual_error.tolist() if actual_error is not None else None):
                    failures.append([ns,'GUI error vector'])
                if abs(d['truth_range_m']-math.dist(station,truth['position']))>1e-12 or d['stats']['n']!=len(gui_errors):
                    failures.append([ns,'GUI distance/count'])
                if gui_errors:
                    ge=np.array(gui_errors)
                    if abs(d['stats']['rmse']-float(np.sqrt(np.mean(np.sum(ge*ge,axis=1)))))>1e-10 or max(abs(np.array(d['stats']['bias'])-ge.mean(axis=0)))>1e-10:
                        failures.append([ns,'GUI cumulative statistics'])
                if ns not in expected_ns:
                    continue
                gui_count+=1
                if d['truth']!=truth['position'] or d['estimate']!=est['position'] or d['valid']!=obs['valid'] or d['dust']!=obs['dust'] or d['measured_range_m']!=obs['range_m']:
                    failures.append([ns,'GUI pairing'])
                if not d['phase'].startswith(name+' / STATIC'):
                    failures.append([ns,'GUI case'])
                if name=='C' and d['stats']['n']!=0:
                    failures.append([ns,'GUI invalid stats'])
            if gui_count!=100:
                failures.append(['GUI missing',gui_count])
        exits=json.loads((out/name/'process_exit.json').read_text())
        if any(e['returncode']!=0 for e in exits):
            failures.append(['process exits',exits])
        summary[name]={'passed':not failures,'expected_samples':100,'paired_samples':sum(not r.get('missing') for r in rows),
                       'valid_samples':valid_count,'missing_samples':sum(bool(r.get('missing')) for r in rows),
                       'window_s':'1.0 <= t < 11.0; first 1.0, last 10.9','failures':failures,
                       'range':statistics(ranges),'xyz':[statistics([e[i] for e in errors]) for i in range(3)],
                       'rmse_3d_mm':float(np.sqrt(np.mean(np.sum(np.square(errors),axis=1)))) if errors else None,
                       'max_radial_residual_m':max(residuals) if residuals else None,
                       'first_sample':rows[0],'gui_paired_samples':gui_count,
                       'gui_numeric_status':'passed' if gui_count==100 and not failures else 'not verified or failed',
                       'gui_visual_status':'requires actual window inspection evidence'}
    save(out/'upstream_direct.json',direct)
    save(out/'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    if any(not v['passed'] for v in summary.values()):
        raise RuntimeError('存在未通过验收项')


def main():
    """解析准备或审计命令；输入命令行；无返回值。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['prepare','audit'])
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    if args.action=='prepare':
        prepare(root,args.output,args.archive)
    else:
        audit(root,args.output)


if __name__=='__main__':
    main()
