"""按整数时间戳审计原始数据并计算各阶段指标。"""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import numpy as np


def point(obs, cfg):
    """将角距转世界坐标；输入观测与外参；返回XYZ。"""
    d, a, e = obs['range_m'], obs['azimuth_rad']+cfg['station_yaw_rad'], obs['elevation_rad']
    return np.array(cfg['station_xyz_m'])+d*np.array([math.cos(e)*math.cos(a), math.cos(e)*math.sin(a), math.sin(e)])


def metrics(error):
    """计算一次运行的位置指标；输入N×3米制误差；返回毫米制指标。"""
    mm = error*1000
    norm = np.linalg.norm(mm, axis=1)
    result = {'n':len(mm), 'rmse3d_mm':float(np.sqrt(np.mean(norm**2))), 'p95_3d_mm':float(np.quantile(norm,.95)),
              'max3d_mm':float(max(norm)), 'p95_abs_x_mm':float(np.quantile(abs(mm[:,0]),.95))}
    for i, axis in enumerate('xyz'):
        result.update({f'bias_{axis}_mm':float(mm[:,i].mean()), f'std_{axis}_mm':float(mm[:,i].std(ddof=1)),
                       f'rmse_{axis}_mm':float(np.sqrt(np.mean(mm[:,i]**2)))})
    return result


def audit(path, cfg):
    """审计并导出对齐数据；输入运行目录和标定；返回质量报告。"""
    path = Path(path)
    meta = json.loads((path/'manifest.json').read_text())
    data, diagnostics, duplicates = {}, {}, 0
    with gzip.open(path/'raw.jsonl.gz', 'rt') as stream:
        for line in stream:
            row = json.loads(line)
            topic, ns, msg = row['topic'], row['stamp_ns'], row['message']
            if topic == '/experiment/noise_diagnostic':
                key = (ns, msg['kind'])
                duplicates += int(key in diagnostics)
                diagnostics[key] = msg
            else:
                table = data.setdefault(topic,{})
                duplicates += int(ns in table)
                table[ns] = msg
    stamps = list(range(100000000,60000000001,100000000))
    expected = set(stamps)
    missing = {t: len(expected-set(values)) for t,values in data.items()}
    assert len(data)==12 and not any(missing.values()) and duplicates==0, (len(data),missing,duplicates)
    assert len(diagnostics)==1800
    subscriptions = {t for t,_ in meta['solver_subscriptions']}
    assert subscriptions == {'/total_station/observation','/total_station/prism2/observation','/inclinometer/observation'}
    assert {t for t,_ in meta['noise_subscriptions']} == {'/experiment/ideal/p0','/experiment/ideal/p1','/experiment/ideal/p2'}
    errors, rows, zrows, noise_rows = [], [], [], []
    ideal_max = 0.0
    for ns in stamps:
        gt = data['/ground_truth'][ns]['pose']['pose']
        truth = np.array([gt['position'][k] for k in 'xyz'])
        result = data['/body/estimate'][ns]
        assert result['valid'], result
        estimate = np.array(result['position'])
        error = estimate-truth
        errors.append(error)
        # 核对运动工况的真实位置，不用规定轨迹替代误差评价真值。
        prescribed = np.array([0,85+.1*min(50,max(0,ns/1e9-5)),.001])
        assert np.linalg.norm(truth-prescribed)<1e-8
        row = [ns,ns/1e9,*truth,*estimate,*error,float(np.linalg.norm(error)),result['yaw_rad']]
        zrow, nrow = [], []
        for kind in range(3):
            ideal = data['/experiment/ideal/p'+str(kind)][ns]
            diag = diagnostics[(ns,kind)]
            topic = ['/total_station/raw_observation','/total_station/prism2/raw_observation','/inclinometer/observation'][kind]
            measured = data[topic][ns]
            assert ideal['valid'] and measured['valid'] and not ideal['noise']
            assert diag['seed']==meta['seed']
            for channel in diag['channels']:
                field = channel['field']
                assert channel['ideal']==ideal[field] and channel['measured']==measured[field]
                assert measured[field]==ideal[field]+channel['error']
                assert abs(channel['error']-channel['z']*channel['sigma'])<1e-18
                if channel['sigma']==0:
                    assert measured[field]==ideal[field]
                zrow.append(channel['z'])
                nrow.append(channel['error'])
            if kind<2:
                final_topic = ['/total_station/observation','/total_station/prism2/observation'][kind]
                final = data[final_topic][ns]
                assert final['valid'] and not final['dust']['enabled']
                for f in ['range_m','azimuth_rad','elevation_rad']:
                    assert final[f]==measured[f]
                target = ['prism_optical_center','prism_front_optical_center'][kind]
                assert final['target_id']==target
                p = point(final,cfg)
                pgt = np.array([data[['/prism/truth','/prism2/truth'][kind]][ns]['point'][k] for k in 'xyz'])
                ideal_max = max(ideal_max,float(np.linalg.norm(point(ideal,cfg)-pgt)))
                row.extend([*p,*pgt,*list(p-pgt)])
        rows.append(row)
        zrows.append(zrow)
        noise_rows.append(nrow)
    error = np.array(errors)
    assert ideal_max<1e-8
    if meta['group']=='G0':
        assert np.linalg.norm(error,axis=1).max()<1e-8
    z = np.array(zrows)
    assert all(not np.array_equal(z[:,i],z[:,j]) for i in range(8) for j in range(i))
    time_s = np.array(stamps)/1e9
    report = {'passed':True,'matched':600,'duplicates':duplicates,'missing':missing,'ideal_max_error_m':ideal_max,
              'phases':{},'z_mean':z.mean(axis=0).tolist(),'z_std':z.std(axis=0,ddof=1).tolist(),
              'z_hash':hashlib.sha256(z.tobytes()).hexdigest(),
              'noise_hash':hashlib.sha256(np.array(noise_rows).tobytes()).hexdigest(),
              'position_hash':hashlib.sha256(np.array(rows)[:,5:8].tobytes()).hexdigest()}
    for name,mask in [('initial',time_s<5),('motion',(time_s>=5)&(time_s<55)),('final',time_s>=55)]:
        report['phases'][name]=metrics(error[mask])
    header=['stamp_ns','time_s']+[f'{prefix}_{a}_m' for prefix in ['truth','estimate','error'] for a in 'xyz']+['error3d_m','yaw_error_rad']
    for i in [1,2]:
        header += [f'p{i}_{prefix}_{a}_m' for prefix in ['estimate','truth','error'] for a in 'xyz']
    with (path/'aligned.csv').open('w',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)
    np.savez_compressed(path/'arrays.npz',time=time_s,error=error,z=z,noise=np.array(noise_rows))
    report['raw_sha256']=hashlib.sha256((path/'raw.jsonl.gz').read_bytes()).hexdigest()
    (path/'audit.json').write_text(json.dumps(report,indent=2))
    return report
