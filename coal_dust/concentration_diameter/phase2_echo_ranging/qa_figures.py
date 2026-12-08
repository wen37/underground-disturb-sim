"""通过外部科研绘图审计脚本检查最终PDF，不修改实验数据。"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    """批量执行图表核查；输入报告目录和工具目录；返回无。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--tools', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    env = dict(os.environ, PYTHONPATH=str(root/'qa_dependencies'))
    output = args.report/'qa'
    output.mkdir(exist_ok=True)
    records = []
    for pdf in sorted(args.report.glob('*.pdf')):
        for kind, script, extra in [
            ('text','audit_pdf_text.py',['--json']),
            ('collision','audit_figure_collisions.py',['--json-out',str(output/f'{pdf.stem}.collision.json')])]:
            result = subprocess.run([sys.executable,str(args.tools/script),str(pdf),*extra], env=env, capture_output=True, text=True)
            (output/f'{pdf.stem}.{kind}.log').write_text(result.stdout+result.stderr)
            records.append(dict(figure=pdf.name, check=kind, exit_code=result.returncode))
    result = subprocess.run([sys.executable,str(args.tools/'validate_figure.py'),str(root/'report.py'),'--backend','python','--json'], capture_output=True,text=True)
    (output/'source_preflight.json').write_text(result.stdout+result.stderr)
    (output/'summary.json').write_text(json.dumps(records,indent=2))
    print(json.dumps(records,indent=2))


if __name__ == '__main__':
    main()
