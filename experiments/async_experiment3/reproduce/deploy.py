"""备份并安装异步实验节点和静止工况开关。"""
from pathlib import Path
import datetime
import json
import shutil
import sys


def main():
    """部署实验扩展；输入工作空间；返回无。"""
    ws = Path(sys.argv[1]).resolve()
    stage = Path(__file__).resolve().parent
    source = ws / 'src/coal_heading'
    backup = ws / 'scene_backups' / ('async_experiment3_' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
    backup.mkdir(parents=True)
    for name in ['CMakeLists.txt', 'src/heading_experiment.cpp']:
        dest = backup / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, dest)
    node = source / 'scripts/alternating_observer.py'
    if node.exists():
        shutil.copy2(node, backup / node.name)
    shutil.copy2(stage / node.name, node)
    node.chmod(0o755)
    # 默认开启运动，只有实验世界显式关闭时才保持初始位置。
    path = source / 'src/heading_experiment.cpp'
    text = path.read_text()
    if 'motion_enabled_' not in text:
        text = text.replace('initial_y_ = sdf->Get<double>', 'motion_enabled_ = sdf->Get<bool>("motion_enabled", true).first;\n    initial_y_ = sdf->Get<double>')
        text = text.replace('y = initial_y_ + 0.1 *', 'y = initial_y_ + (motion_enabled_ ? 0.1 : 0.0) *')
        text = text.replace('bool experiment_{false};', '// 实验静止开关默认不改变普通场景运动。\n  bool motion_enabled_{true};\n  bool experiment_{false};')
        path.write_text(text)
    cmake = source / 'CMakeLists.txt'
    line = 'install(PROGRAMS scripts/alternating_observer.py DESTINATION lib/${PROJECT_NAME})'
    if line not in cmake.read_text():
        cmake.write_text(cmake.read_text() + '\n# 安装实验专用异步采样器。\n' + line + '\n')
    out = ws / 'experiments/async_experiment3'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'deployment.json').write_text(json.dumps({'backup': str(backup), 'modified': ['CMakeLists.txt', 'src/heading_experiment.cpp', 'scripts/alternating_observer.py']}, indent=2))
    print(backup)


if __name__ == '__main__':
    main()
