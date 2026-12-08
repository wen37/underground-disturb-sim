"""部署实验专用节点并保存完整复现快照。"""
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys


def main():
    """备份并安装实验文件；输入工作空间与结果目录；返回无。"""
    ws, out=map(Path,sys.argv[1:3])
    source=ws/'src/coal_heading'
    stage=Path(__file__).resolve().parent
    backup=ws/'scene_backups'/('gaussian_experiment2_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
    backup.mkdir(parents=True)
    shutil.copy2(source/'CMakeLists.txt',backup/'CMakeLists.txt')
    if (source/'scripts/gaussian_observer.py').exists():
        shutil.copy2(source/'scripts/gaussian_observer.py',backup/'gaussian_observer.py')
    shutil.copy2(stage/'gaussian_observer.py',source/'scripts/gaussian_observer.py')
    (source/'scripts/gaussian_observer.py').chmod(0o755)
    cmake=source/'CMakeLists.txt'
    line='install(PROGRAMS scripts/gaussian_observer.py DESTINATION lib/${PROJECT_NAME})'
    if line not in cmake.read_text():
        cmake.write_text(cmake.read_text()+'\n# 安装独立实验加噪层，普通启动入口保持不变。\n'+line+'\n')
    out.mkdir(parents=True,exist_ok=True)
    snap=out/'snapshot'
    for folder in ['config','launch','src']:
        shutil.copytree(source/folder,snap/folder,dirs_exist_ok=True)
    for name in ['body_position_solver.py','inclinometer.py','dust_observer.py','gaussian_observer.py']:
        (snap/'scripts').mkdir(parents=True,exist_ok=True)
        shutil.copy2(source/'scripts'/name,snap/'scripts'/name)
    shutil.copytree(stage,out/'reproduce',dirs_exist_ok=True)
    manifest={str(p.relative_to(snap)):hashlib.sha256(p.read_bytes()).hexdigest() for p in snap.rglob('*') if p.is_file()}
    (out/'snapshot_hashes.json').write_text(json.dumps(manifest,indent=2))
    print('BACKUP',backup)


if __name__=='__main__':
    main()
