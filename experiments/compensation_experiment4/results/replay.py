"""回放实验3原始异步观测，进行配对时间补偿实验。"""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def save_csv(path, rows):
    """写出表格；输入路径与记录列表；返回无。"""
    with path.open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def travel(t):
    """预设累计位移；输入秒；返回米。"""
    return .1 * min(50, max(0, t-5))


def corrupt(values, sigmas, channels, seed, stamp):
    """复用实验2的逐通道随机流；输入观测、标准差、通道、种子及时间戳；返回观测数组。"""
    result = np.array(values, dtype=float)
    if seed:
        for k, channel in enumerate(channels):
            rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([seed, channel, stamp & 0xffffffff, stamp >> 32])))
            result[k] += sigmas[k]*rng.standard_normal()
    return result


def rotation(pitch, roll, yaw):
    """构造工程约定旋转；输入三个弧度角；返回矩阵。"""
    c, s = np.cos([pitch, roll, yaw]), np.sin([pitch, roll, yaw])
    return np.array([[c[2],-s[2],0],[s[2],c[2],0],[0,0,1]]) @ np.array([[1,0,0],[0,c[0],-s[0]],[0,s[0],c[0]]]) @ np.array([[c[1],0,s[1]],[0,1,0],[-s[1],0,c[1]]])


def locate(points, offsets, pitch, roll):
    """解算参考点；输入两棱镜世界坐标、安装偏移和倾角；返回位置。"""
    baseline = points[1]-points[0]
    level = rotation(pitch, roll, 0) @ (offsets[1]-offsets[0])
    yaw = math.atan2(baseline[1],baseline[0])-math.atan2(level[1],level[0])
    return np.mean(points-offsets @ rotation(pitch,roll,yaw).T, axis=0)


def interval(values):
    """种子均值区间；输入30个运行指标；返回均值与95%区间。"""
    mean = np.mean(values)
    half = 2.045229642*np.std(values, ddof=1)/np.sqrt(30)
    return mean, mean-half, mean+half


def main():
    """执行六组回放并出图；输入实验3目录和新结果目录；返回无。"""
    src, out = map(Path, sys.argv[1:3])
    out.mkdir(parents=True, exist_ok=False)
    raw = src/'runs/A1/raw.jsonl.gz'
    shutil.copy2(raw,out/'A1.raw.jsonl.gz')
    shutil.copy2(__file__,out/'replay.py')
    ref = src/'snapshot/config/heading_reference.json'
    shutil.copy2(ref,out/ref.name)
    cfg = json.loads(ref.read_text())
    offsets = np.array([cfg['prism_offset_m'],cfg['prism_front_offset_m']])
    digest = hashlib.sha256(raw.read_bytes()).hexdigest()
    assert digest == json.loads((src/'sha256.json').read_text())['runs/A1/raw.jsonl.gz']
    # 从正式输出提取观测；评价真值独立索引。
    obs, tilts, truth = [], {}, {}
    topics = ['/total_station/observation','/total_station/prism2/observation']
    for line in gzip.open(raw,'rt'):
        row = json.loads(line)
        topic, msg, ns = row['topic'],row['message'],row['stamp_ns']
        if topic in topics:
            assert msg['valid'] and not msg['noise'] and not msg['dust']['enabled']
            assert msg['units'] == 'm,rad' and msg['frame_id'] == 'station' and msg['stamp_ns'] == ns
            assert msg['target_id'] == ['prism_optical_center','prism_front_optical_center'][topics.index(topic)]
            obs.append((ns, topics.index(topic), msg))
        elif topic == '/inclinometer/observation':
            assert msg['valid'] and msg['units'] == 'rad' and ns not in tilts and not msg['noise']
            tilts[ns] = msg
        elif topic == '/ground_truth':
            assert ns not in truth and msg['child_frame_id'] == 'base_link'
            p = msg['pose']['pose']['position']
            truth[ns] = np.array([p[a] for a in 'xyz'])
    assert len(tilts)==600 and all(ns in truth and ns in tilts for ns,_,_ in obs)
    obs.sort()
    assert [(n,i) for n,i,_ in obs] == [(100000000+k*2400000000,k%2) for k in range(25)]
    details, inputs, metrics = [], [], []
    for seed in range(31):
        history = [[],[]]
        for k,(ns,i,msg) in enumerate(obs):
            t = ns/1e9
            d0 = msg['range_m']
            d,a,e = corrupt([d0,msg['azimuth_rad'],msg['elevation_rad']], [.001+1.5e-6*d0,*[math.radians(2/3600)]*2], range(3*i,3*i+3),seed,ns)
            tilt = tilts[ns]
            pitch,roll = corrupt([tilt['pitch_rad'],tilt['roll_rad']],[math.radians(.02)]*2,[6,7],seed,ns)
            inputs.append(dict(seed=seed,stamp_ns=ns,target=i+1,range_m=d,azimuth_rad=a,elevation_rad=e,pitch_rad=pitch,roll_rad=roll))
            a += cfg['station_yaw_rad']
            point = np.array(cfg['station_xyz_m'])+d*np.array([math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)])
            history[i].append((ns,point))
            j = 1-i
            if not history[j]:
                continue
            old_ns,old = history[j][-1]
            dt = (ns-old_ns)/1e9
            for method in range(3):
                if method == 2 and len(history[j]) < 2:
                    continue
                # 三种方法只改变旧目标位移，历史与当前观测均保留原始时间戳。
                velocity = np.zeros(3)
                earlier = None
                if method == 1:
                    velocity[1] = (travel(t)-travel(old_ns/1e9))/dt
                if method == 2:
                    earlier,prior = history[j][-2]
                    velocity = (old-prior)/((old_ns-earlier)/1e9)
                shift = velocity*dt
                points = np.empty((2,3))
                points[i],points[j] = point,old+shift
                estimate = locate(points,offsets,pitch,roll)
                error = estimate-truth[ns]
                window_start = history[j][-2][0] if len(history[j]) >= 2 else None
                stage = '初始化' if window_start is None else '启动' if window_start < 5000000000 else '匀速' if ns <= 55000000000 else '停止'
                required = truth[ns]-truth[old_ns]
                record = dict(group=method+(3 if seed else 0),seed=seed,k=k,stage=stage,stamp_ns=ns,old_ns=old_ns,history_ns=earlier,current_target=i+1,
                              truth_ns=ns, velocity_error_y=velocity[1]-required[1]/dt if method==2 else None)
                for prefix,vec in [('original_current',point),('original_old',old),('required_shift',required),('shift_error',shift-required),('v_ref',required/dt),('v',velocity),('shift',shift),('p1',points[0]),('p2',points[1]),('estimate',estimate),('truth',truth[ns]),('error',error)]:
                    record.update({prefix+'_'+axis:v for axis,v in zip('xyz',vec)})
                record['error3d_m'] = np.linalg.norm(error)
                details.append(record)
        # 先完成无噪声正确性验收，再允许含噪声处理。
        if seed == 0:
            for r in details:
                if r['group']==0 and r['stage']=='匀速':
                    assert abs(r['error_y']+.12)<1e-8
                if r['group']==1 or (r['group']==2 and r['stage']=='匀速'):
                    assert r['error3d_m'] < 1e-8
            uniform = [[r for r in details if r['group']==g and r['stage']=='匀速'] for g in (1,2)]
            assert len(uniform[0])==len(uniform[1])==17
            assert all(np.linalg.norm([x['estimate_'+a]-y['estimate_'+a] for a in 'xyz'])<1e-8 for x,y in zip(*uniform))
    # 按种子、共同评价时间和阶段分别统计，保留配对差值。
    for g in range(6):
        for seed in ([0] if g<3 else range(1,31)):
            allrows = [r for r in details if r['group']==g and r['seed']==seed]
            assert len(allrows)==(22 if g%3==2 else 24)
            for stage,n in [('全程',22),('启动',3),('匀速',17),('停止',2)]:
                rr=[r for r in allrows if r['k']>=3 and (stage=='全程' or r['stage']==stage)]
                assert len(rr)==n
                err=np.array([[r['error_'+a] for a in 'xyz'] for r in rr])*1000
                norm=np.linalg.norm(err,axis=1)
                item=dict(group=g,seed=seed,stage=stage,n=n,first_s=allrows[0]['stamp_ns']/1e9,output_rate=len(allrows)/25)
                for idx,axis in enumerate('xyz'):
                    item['bias_'+axis]=np.mean(err[:,idx])
                    item['rmse_'+axis]=np.sqrt(np.mean(err[:,idx]**2))
                item.update(rmse3d=np.sqrt(np.mean(norm**2)),max3d=max(norm))
                metrics.append(item)
    save_csv(out/'逐次指标_mm.csv',metrics)
    save_csv(out/'输入观测.csv',inputs)
    save_csv(out/'逐时刻解算_m.csv',details)
    summary, paired = [], []
    for stage in ['全程','启动','匀速','停止']:
        for g in range(6):
            rr=[r for r in metrics if r['group']==g and r['stage']==stage]
            for key in ['rmse_x','rmse_y','rmse_z','rmse3d','bias_x','bias_y','bias_z','max3d']:
                vals=[r[key] for r in rr]
                m,lo,hi=interval(vals) if g>=3 else (vals[0],None,None)
                summary.append(dict(stage=stage,group=g,metric=key,mean_mm=m,ci_low=lo,ci_high=hi))
        for g,base in [(4,3),(5,3),(5,4)]:
            for seed in range(1,31):
                rr={r['group']:r for r in metrics if r['seed']==seed and r['stage']==stage}
                paired.append(dict(stage=stage,seed=seed,group=g,base=base,delta_mm=rr[g]['rmse3d']-rr[base]['rmse3d'],delta_y_mm=rr[g]['rmse_y']-rr[base]['rmse_y']))
    save_csv(out/'分组统计_mm.csv',summary)
    save_csv(out/'配对差值_mm.csv',paired)
    pair_ci = []
    for stage in ['全程','启动','匀速','停止']:
        for g,base in [(4,3),(5,3),(5,4)]:
            subset = [r for r in paired if (r['stage'],r['group'],r['base'])==(stage,g,base)]
            for field in ['delta_mm','delta_y_mm']:
                m,lo,hi = interval([r[field] for r in subset])
                pair_ci.append(dict(stage=stage,comparison=f'E{g}-E{base}',metric=field,mean=m,low=lo,high=hi))
    save_csv(out/'配对置信区间_mm.csv',pair_ci)
    hashes = []
    for seed in range(31):
        shared = [r for r in inputs if r['seed']==seed]
        signature = hashlib.sha256(json.dumps(shared,sort_keys=True).encode()).hexdigest()
        for method in range(3):
            group = method+(3 if seed else 0)
            stamps = [r['stamp_ns'] for r in details if r['group']==group and r['seed']==seed]
            assert stamps == [r['stamp_ns'] for r in shared[(3 if method==2 else 1):]]
            hashes.append(dict(seed=seed,group=group,hash=signature,first_ns=stamps[0],valid=len(stamps),denominator=25,missing=0,duplicate=0,initializing=25-len(stamps)))
    save_csv(out/'输入核对.csv',hashes)
    # 画出误差来源、速度滞后及配对改善量。
    for mode in ['position','velocity','groups','paired']:
        fig,ax=plt.subplots(figsize=(7,4),layout='constrained')
        if mode in ['position','velocity']:
            for g in ([0,1,2] if mode=='position' else [1,2]):
                rr=[r for r in details if r['group']==g and r['k']>=3]
                ax.plot([r['stamp_ns']/1e9 for r in rr],[r['error_y']*1000 if mode=='position' else (r['v_ref_y'] if g==1 else r['v_y']) for r in rr],'.-',label=('Reference interval velocity' if g==1 else 'B2 history estimate') if mode=='velocity' else 'E'+str(g))
            for tt in [5,55]:
                ax.axvline(tt,color='gray',ls=':')
            ax.set(xlabel='Simulation time (s)',ylabel='Signed Y error (mm)' if mode=='position' else 'Y velocity over prediction interval (m/s)')
        elif mode=='groups':
            for g in range(6):
                r=next(r for r in summary if r['stage']=='全程' and r['group']==g and r['metric']=='rmse3d')
                ax.errorbar('E'+str(g),r['mean_mm'],yerr=None if g<3 else r['ci_high']-r['mean_mm'],fmt='o',capsize=4)
            ax.set_yscale('symlog',linthresh=1)
            ax.set_ylabel('3D RMSE (mm), mean and 95% CI')
        else:
            for g,base in [(4,3),(5,3),(5,4)]:
                vals=[r['delta_mm'] for r in paired if r['stage']=='全程' and r['group']==g and r['base']==base]
                ax.plot(range(1,31),vals,'.',label=f'E{g} minus E{base}')
            ax.axhline(0,color='gray',ls=':')
            ax.set(xlabel='Noise seed',ylabel='Paired difference in 3D RMSE (mm)')
        if mode!='groups':
            ax.legend()
        fig.savefig(out/(mode+'.png'),dpi=220)
        plt.close(fig)
    print([(r['group'],r['mean_mm'],r['ci_low'],r['ci_high']) for r in summary if r['stage']=='全程' and r['metric']=='rmse3d'])
    print('paired',interval([r['delta_mm'] for r in paired if r['stage']=='全程' and r['group']==5 and r['base']==3]))
    print('uniform',[r['mean_mm'] for r in summary if r['stage']=='匀速' and r['metric']=='rmse3d'])


if __name__ == '__main__':
    main()
