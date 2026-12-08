"""顺序运行三个独立异步观测工况。"""
import json
from pathlib import Path
import subprocess
import sys


def main():
    """执行指定工况；输入结果根目录及可选工况名；返回无。"""
    out = Path(sys.argv[1]).resolve()
    names = sys.argv[2:] or ['A0', 'A1', 'A1_repeat']
    for name in names:
        cfg = {'start_ns': 100000000, 'interval_ns': 2400000000,
               'end_ns': 60000000000, 'static': name == 'A0'}
        subprocess.run([sys.executable, str(Path(__file__).with_name('run_one.py')),
                        '--out', str(out/'runs'/name), '--config', json.dumps(cfg)], check=True)


if __name__ == '__main__':
    main()
