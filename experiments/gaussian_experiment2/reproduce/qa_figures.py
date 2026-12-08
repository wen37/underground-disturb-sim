"""检查最终PDF的字体和文字碰撞，保存机器可读结果。"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    """逐图执行PDF审核；输入结果目录和技能脚本目录；返回无。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--audit-dir',type=Path,required=True)
    args=parser.parse_args()
    env=os.environ.copy()
    env['PYTHONPATH']=str(Path(__file__).resolve().parent/'deps')
    results=[]
    for pdf in (args.root/'图表').glob('*.pdf'):
        for script in ['audit_pdf_text.py','audit_figure_collisions.py']:
            command=[sys.executable,str(args.audit_dir/script),str(pdf)]
            if script=='audit_figure_collisions.py':
                command+=['--json-out',str(args.root/'qa'/(pdf.stem+'.collisions.json'))]
            run=subprocess.run(command,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
            (args.root/'qa'/(pdf.stem+'.'+script+'.txt')).write_text(run.stdout+run.stderr,encoding='utf-8')
            results.append({'file':pdf.name,'check':script,'returncode':run.returncode})
    (args.root/'qa/figure_checks.json').write_text(json.dumps(results,indent=2))
    print(json.dumps(results,ensure_ascii=False))


if __name__=='__main__':
    main()
