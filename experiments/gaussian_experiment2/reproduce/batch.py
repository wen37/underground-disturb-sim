#!/usr/bin/env python3
"""运行完整211次Gazebo实验；失败目录保留，运行间采用独立进程。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from audit_run import audit


def jobs():
    """生成预先规定的分组和种子；无输入；返回配置列表。"""
    result=[]
    for group,flags in [('G0',(0,0,0)),('G1',(1,0,0)),('G2',(0,1,0)),('G3',(1,1,0)),('G4',(0,0,1)),('G5',(1,1,1)),('G5_half',(1,1,1)),('G5_double',(1,1,1))]:
        for seed in ([0] if group=='G0' else range(1,31)):
            result.append(dict(group=group,seed=seed,range=bool(flags[0]),angle=bool(flags[1]),tilt=bool(flags[2]),
                               multiplier=.5 if group=='G5_half' else 2.0 if group=='G5_double' else 1.0,
                               range_sigma_m=.001,range_ppm=1.5,azimuth_sigma_arcsec=2.0,
                               elevation_sigma_arcsec=2.0,pitch_sigma_deg=.02,roll_sigma_deg=.02))
    return result


def main():
    """先试运行再分工执行隔离批次；输入输出根目录和工作进程数；返回无。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=4)
    args=parser.parse_args()
    root=args.root.resolve()
    root.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((root/'snapshot/config/heading_reference.json').read_text())
    (root/'planned_runs.json').write_text(json.dumps(jobs(),indent=2))

    def execute(config,worker,name=None):
        """运行并审计一个工况；输入参数、隔离编号和可选名称；返回质量报告。"""
        out=root/'runs'/(name or f"{config['group']}_seed{config['seed']:02d}")
        if (out/'audit.json').exists():
            return json.loads((out/'audit.json').read_text())
        if out.exists():
            raise RuntimeError('存在未通过记录，需检查后另建重试目录：'+str(out))
        process=subprocess.run([sys.executable,str(Path(__file__).with_name('run_one.py')),'--out',str(out),'--config',json.dumps(config),'--worker',str(worker)])
        assert process.returncode==0,str(out)
        report=audit(out,cfg)
        print('PASS',out.name,report['phases']['motion']['rmse3d_mm'],flush=True)
        return report

    # 端到端基线及同种子重跑通过后，才启动批量实验。
    execute(jobs()[0],0)
    pilot=next(j for j in jobs() if j['group']=='G5' and j['seed']==1)
    first=execute(pilot,0)
    repeated=execute(pilot,0,'PILOT_G5_seed01_repeat')
    assert first['noise_hash']==repeated['noise_hash'] and first['position_hash']==repeated['position_hash']
    (root/'pilot_check.json').write_text(json.dumps({'passed':True,'noise_reproducible':True,'position_reproducible':True},indent=2))
    remaining=[j for j in jobs() if not (root/'runs'/f"{j['group']}_seed{j['seed']:02d}"/'audit.json').exists()]

    def worker(index):
        """按隔离域串行运行分配工况；输入工作编号；返回完成数。"""
        count=0
        for config in remaining[index::args.workers]:
            execute(config,index)
            count+=1
        return count

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        completed=list(pool.map(worker,range(args.workers)))
    print('BATCH_COMPLETE',sum(completed),flush=True)


if __name__=='__main__':
    main()
