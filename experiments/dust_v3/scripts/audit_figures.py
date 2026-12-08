"""对已导出的图像执行文字、碰撞和源码审计。"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    """审计阶段图像；输入图目录、审计工具目录和Python依赖目录；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--figures', type=Path, required=True)
    parser.add_argument('--tools', type=Path, required=True)
    parser.add_argument('--dependencies', type=Path, required=True)
    args = parser.parse_args()
    env = dict(os.environ, PYTHONPATH=str(args.dependencies))
    checks = []
    for pdf in sorted(args.figures.glob('*.pdf')):
        if 'collision' in pdf.name:
            continue
        for tool, options in [('audit_pdf_text.py', ['--min-pt', '5']),
                              ('audit_figure_collisions.py', ['--json-out', str(pdf.with_suffix('.collision.json'))])]:
            result = subprocess.run([sys.executable, str(args.tools / tool), str(pdf), *options],
                                    capture_output=True, text=True, env=env)
            (args.figures / (pdf.stem+'.'+tool+'.txt')).write_text(result.stdout+result.stderr)
            checks.append(dict(file=pdf.name, tool=tool, returncode=result.returncode))
    (args.figures / 'audit_summary.json').write_text(json.dumps(checks, indent=2))
    print(json.dumps(checks, indent=2))
    assert all(c['returncode'] == 0 for c in checks), '图像审计尚未全部通过'


if __name__ == '__main__':
    main()
