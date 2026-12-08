"""复制实验结果到指定交付目录，保留代码快照和失败记录。"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import platform
import sys


def main():
    """导出本次实验；输入WSL结果根目录、交付目录及工作空间；返回无。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('target',type=Path)
    parser.add_argument('workspace',type=Path)
    args=parser.parse_args()
    source,target,ws=args.source,args.target,args.workspace
    snap=source/'snapshot'
    installed=ws/'install/coal_face_sim'
    shutil.copy2(installed/'lib/coal_face_sim/gaussian_observer.py',snap/'scripts/gaussian_observer.py')
    (snap/'worlds').mkdir(exist_ok=True)
    shutil.copy2(installed/'share/coal_face_sim/worlds/heading_200m.sdf',snap/'worlds/heading_200m.sdf')
    (snap/'dust').mkdir(exist_ok=True)
    shutil.copy2(installed/'share/coal_face_sim/dust/lidar_v2/model_config.json',snap/'dust/model_config.json')
    # 仅复制复现源文件，不复制本次本地安装的绘图依赖目录。
    for p in Path(__file__).resolve().parent.iterdir():
        if p.is_file() and p.suffix in ['.py','.mjs','.txt']:
            shutil.copy2(p,source/'reproduce'/p.name)
    import numpy
    (source/'runtime.json').write_text(json.dumps({'python':sys.version,'platform':platform.platform(),'numpy':numpy.__version__,
        'ros':'Humble','world_step_s':.002,'real_time_update_rate':2000,'truth_source':'Gazebo WorldPose / Odometry',
        'formal_runs':211,'additional_reproducibility_run':1},indent=2))
    hashes={str(p.relative_to(snap)):hashlib.sha256(p.read_bytes()).hexdigest() for p in snap.rglob('*') if p.is_file()}
    (source/'snapshot_hashes.json').write_text(json.dumps(hashes,indent=2))
    target.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source,target,dirs_exist_ok=True)
    print('EXPORTED',target)


if __name__=='__main__':
    main()
