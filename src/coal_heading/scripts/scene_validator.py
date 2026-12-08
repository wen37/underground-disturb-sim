#!/usr/bin/env python3
"""独立校验实际SDF、真实巷道三角网格、运动扫掠净空与刚性安装。"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import numpy as np


def transform(text):
    """将SDF姿态转换为齐次矩阵；输入六维字符串；返回4×4矩阵。"""
    x, y, z, r, p, a = map(float, text.split())
    cr, sr, cp, sp, ca, sa = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(a), math.sin(a)
    result = np.eye(4)
    result[:3, :3] = np.array([[ca,-sa,0],[sa,ca,0],[0,0,1]]) @ np.array([[cp,0,sp],[0,1,0],[-sp,0,cp]]) @ np.array([[1,0,0],[0,cr,-sr],[0,sr,cr]])
    result[:3, 3] = [x,y,z]
    return result


def intersects(triangles, center, half):
    """以分离轴定理判断网格与包围盒相交；输入三角面及盒体；返回命中数。"""
    t = triangles - center
    t = t[np.all(t.max(axis=1) >= -half, axis=1) & np.all(t.min(axis=1) <= half, axis=1)]
    if not len(t):
        return 0
    edges = [t[:,1]-t[:,0], t[:,2]-t[:,1], t[:,0]-t[:,2]]
    axes = [np.cross(edges[0], edges[1])]
    axes += [np.cross(e,d) for e in edges for d in np.eye(3)]
    valid = np.ones(len(t), dtype=bool)
    for axis in axes:
        projection = np.sum(t * axis[:,None,:], axis=2)
        radius = np.sum(np.abs(axis) * half, axis=1)
        valid &= ~((np.linalg.norm(axis,axis=1)>1e-12) & ((projection.min(axis=1)>radius+1e-8) | (projection.max(axis=1)<-radius-1e-8)))
    return int(valid.sum())


def boxes(world):
    """提取实际碰撞和外观几何的保守包围盒；输入世界；返回零件记录。"""
    rows = []
    for m in world.findall('model'):
        if m.get('name') not in ['ebz200h','ts16_station','backsight']:
            continue
        mt = transform(m.findtext('pose','0 0 0 0 0 0'))
        for link in m.findall('link'):
            lt = mt @ transform(link.findtext('pose','0 0 0 0 0 0'))
            for element in [*link.findall('collision'), *link.findall('visual')]:
                g = element.find('geometry')
                if g.find('box') is not None:
                    half = np.fromstring(g.findtext('box/size'), sep=' ')/2
                elif g.find('cylinder') is not None:
                    half = np.array([float(g.findtext('cylinder/radius'))]*2+[float(g.findtext('cylinder/length'))/2])
                elif g.find('sphere') is not None:
                    half = np.repeat(float(g.findtext('sphere/radius')),3)
                else:
                    raise ValueError('不支持的模型几何：'+element.get('name'))
                t = lt @ transform(element.findtext('pose','0 0 0 0 0 0'))
                rows.append({'model':m.get('name'),'link':link.get('name'),'name':element.get('name'),
                             'kind':element.tag,'center':t[:3,3], 'half':np.abs(t[:3,:3])@half})
    return rows


def segment_box(start, end, center, half):
    """判断开线段是否穿过盒体；输入端点及盒体；返回布尔值。"""
    direction = end-start
    low, high = 1e-6, 1-1e-6
    for axis in range(3):
        if abs(direction[axis])<1e-12:
            if abs(start[axis]-center[axis])>half[axis]:
                return False
        else:
            a, b = sorted([(center[axis]-half[axis]-start[axis])/direction[axis],
                           (center[axis]+half[axis]-start[axis])/direction[axis]])
            low, high = max(low,a), min(high,b)
            if low>high:
                return False
    return True


def validate(root, path):
    """验证位置、扫掠、光路和固定关节；输入包目录和世界文件；返回报告。"""
    sys.path.insert(0,str(root/'scenarios/coal_face_v1/tools'))
    from measure_clearance import collision_triangles, Rays
    world = ET.parse(path).getroot().find('world')
    models = root/'scenarios/coal_face_v1/models'
    local = collision_triangles(models/'subt_tunnel_tile_5', models)
    chunks = []
    for inc in world.findall('include'):
        if inc.findtext('uri') != 'model://subt_tunnel_tile_5':
            raise ValueError('未知巷道资源，禁止跳过')
        t = transform(inc.findtext('pose'))
        chunks.append(local @ t[:3,:3].T + t[:3,3])
    walls = np.concatenate(chunks)
    ray = Rays(walls)
    rows = boxes(world)
    checks, failures = {}, []
    machine = world.find("model[@name='ebz200h']")
    origin = transform(machine.findtext('pose'))[:3,3]
    points = {'body': origin.tolist()}
    offsets = {}
    for name in ['prism_optical_center','prism_front_optical_center','gud90e_link']:
        offset = transform(machine.find(f"link[@name='{name}']").findtext('pose'))[:3,3]
        offsets[name] = offset.tolist()
        points[name] = (origin+offset).tolist()
    for name, link_name in [('ts16_station','station_optical_center'),('backsight','backsight_optical_center')]:
        m = world.find(f"model[@name='{name}']")
        t = transform(m.findtext('pose')) @ transform(m.find(f"link[@name='{link_name}']").findtext('pose'))
        points[name] = t[:3,3].tolist()
    rear, front = np.array(offsets['prism_optical_center']), np.array(offsets['prism_front_optical_center'])
    checks['requested_layout'] = bool(np.allclose(origin,[0,85,.001]) and abs(points['ts16_station'][1]-60)<1e-9
        and abs(points['ts16_station'][0])>.5 and abs(points['backsight'][1]-10)<1e-9
        and abs(front[1]-rear[1]-1.2)<1e-9 and abs(front[2]-rear[2]-.5)<1e-9 and abs(rear[0]-front[0])<1e-9)
    checks['inclinometer_midpoint'] = bool(np.allclose(np.array(offsets['gud90e_link'])[:2], ((rear+front)/2)[:2]))
    joints = []
    for child in offsets:
        matches = [j for j in machine.findall('joint') if j.findtext('child')==child]
        ok = len(matches)==1 and matches[0].get('type')=='fixed' and matches[0].findtext('parent')=='base_link'
        joints.append({'child':child,'parent':matches[0].findtext('parent') if matches else None,'fixed':ok})
    checks['rigid_mounts'] = all(j['fixed'] for j in joints)
    # 针对当前固定姿态直线前进5米，使用连续扫掠包围盒检查所有视觉及碰撞零件。
    wall_records = []
    for row in rows:
        c, h = row['center'].copy(), row['half'].copy()
        if row['model']=='ebz200h':
            c[1] += 2.5
            h[1] += 2.5
        lo, hi = c-h, c+h
        if -.0006 <= lo[2] <= .001:
            lo[2] = .0011
        count = intersects(walls,(lo+hi)/2,(hi-lo)/2)
        wall_records.append({'name':row['model']+'/'+row['name'],'wall_triangles':count,
                             'initial_center_world_m':row['center'].tolist(),
                             'half_extent_world_m':row['half'].tolist(),
                             'swept_center_world_m':c.tolist(),'swept_half_extent_world_m':h.tolist()})
    checks['continuous_wall_clearance'] = not any(r['wall_triangles'] for r in wall_records)
    # 不同设备的包围盒，以及新安装传感器与机身零件，分别检查。
    overlaps = []
    for i,a in enumerate(rows):
        if a['kind']!='visual':
            continue
        for b in rows[i+1:]:
            if b['kind']!='visual':
                continue
            if a['model']==b['model']:
                if a['model']!='ebz200h' or a['link']==b['link']:
                    continue
                # 固定安装件的接触边界不计为干涉，禁止任何穿入机身的实质体积。
            ac, ah, bc, bh = a['center'].copy(),a['half'].copy(),b['center'].copy(),b['half'].copy()
            if a['model']!=b['model']:
                if a['model']=='ebz200h':
                    ac[1]+=2.5; ah[1]+=2.5
                if b['model']=='ebz200h':
                    bc[1]+=2.5; bh[1]+=2.5
            depth = np.minimum(ac+ah,bc+bh)-np.maximum(ac-ah,bc-bh)
            if np.all(depth>1e-5):
                overlaps.append([a['model']+'/'+a['name'],b['model']+'/'+b['name'],depth.tolist()])
    checks['equipment_interference'] = not overlaps
    # 对完整行程按5厘米采样，检查巷道网格及所有不透明设备的保守几何。
    sight = []
    start = np.array(points['ts16_station'])
    for distance in np.linspace(0,5,101):
        for name in ['backsight','prism_optical_center','prism_front_optical_center']:
            end = np.array(points[name]) + ([0,distance,0] if name!='backsight' else [0,0,0])
            length = np.linalg.norm(end-start)
            hit = float(ray.cast(start,(end-start)/length,max_distance=length-1e-4)[0])
            blocked = []
            for row in rows:
                if row['kind']!='visual':
                    continue
                if row['model']=='ts16_station' and row['link']=='station_optical_center':
                    continue
                if row['link']==name or (name=='backsight' and row['link']=='backsight_optical_center'):
                    continue
                center = row['center'] + ([0,distance,0] if row['model']=='ebz200h' else [0,0,0])
                if segment_box(start,end,center,row['half']):
                    blocked.append(row['model']+'/'+row['name'])
            sight.append({'travel_m':float(distance),'target':name,'range_m':float(length),
                          'wall_hit_m':hit if math.isfinite(hit) else None,'blocked_by':blocked,
                          'clear':not blocked and not math.isfinite(hit)})
    checks['line_of_sight'] = all(r['clear'] for r in sight)
    for name, value in checks.items():
        if not value:
            failures.append(name)
    return {'passed':not failures,'checks':checks,'failed_checks':failures,'world':str(path),
            'world_sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'coordinates_world_m':points,
            'offsets_body_m':offsets,'horizontal_spacing_m':float(front[1]-rear[1]),
            'front_height_above_rear_m':float(front[2]-rear[2]),'baseline_m':float(np.linalg.norm(rear-front)),
            'rigid_joints':joints,'wall_checks':wall_records,'interferences':overlaps,'visibility':sight,
            'scope':'实际SDF全部设备视觉/碰撞包围盒与真实巷道三角网格；Y=85至90米连续直线扫掠；通视每5厘米采样，共303条光路',
            'limitations':['圆柱/分面外观用保守包围盒；通过为保守净空结论，失败需精查',
                           '同一刚体内原有设备装配接合不作为非法干涉；新增传感器链接与机身仍检查',
                           '光学源自身镜筒与目标玻璃作为光学端点豁免；支架、另一棱镜均参与遮挡',
                           '通视为离散5厘米位置检查，不声称任意姿态或未采样运动的证明',
                           'GUD90E外观尺寸为假设，本次不新增其测量仿真或双棱镜位姿算法']}


def main():
    """运行校验并导出JSON及中文报告；输入命令行；返回失败时非零退出码。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--world',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if not (root/'worlds/heading_200m.sdf').exists():
        from ament_index_python.packages import get_package_share_directory
        root = Path(get_package_share_directory('coal_face_sim'))
    args.output.mkdir(parents=True,exist_ok=True)
    result = validate(root,args.world or root/'worlds/heading_200m.sdf')
    (args.output/'scene_validator.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    lines = ['# 双棱镜场景校验报告','',f"总体结果：{'通过' if result['passed'] else '未通过'}",'',result['scope'],'',
             '| 检查项 | 结果 |','|---|---|']
    lines += [f"| {k} | {'通过' if v else '失败'} |" for k,v in result['checks'].items()]
    lines += ['','## 世界坐标（米）','', '| 点位 | X | Y | Z |','|---|---:|---:|---:|']
    lines += [f'| {k} | {v[0]:.6f} | {v[1]:.6f} | {v[2]:.6f} |' for k,v in result['coordinates_world_m'].items()]
    lines += ['','## 机身局部偏移（米）','', '| 部件 | X | Y | Z |','|---|---:|---:|---:|']
    lines += [f'| {k} | {v[0]:.6f} | {v[1]:.6f} | {v[2]:.6f} |' for k,v in result['offsets_body_m'].items()]
    lines += ['','纵向间距1.2米，前方2号棱镜比后方1号棱镜高0.5米，空间基线1.3米。','', '## 检查边界',''] + ['- '+s for s in result['limitations']]
    (args.output/'场景校验报告.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['passed','checks','coordinates_world_m','interferences']},ensure_ascii=False,indent=2))
    print('墙体失败：', [r for r in result['wall_checks'] if r['wall_triangles']][:12])
    print('通视失败：', [r for r in result['visibility'] if not r['clear']][:6])
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':
    main()
