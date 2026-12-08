"""跟随当前正式批次进程，结束后执行有门槛的统计与报告流水线。"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time


def main():
    """等待指定活进程并汇总；输入进程号及交付目录；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--figure-tools', type=Path, required=True)
    args = parser.parse_args()
    process = Path('/proc') / str(args.pid)
    identity = (process / 'stat').read_text().split()[21]
    command = (process / 'cmdline').read_bytes()
    assert b'run_experiment.py' in command and b'formal' in command
    status_path = args.output / 'reports/pipeline_status.json'
    while process.exists():
        try:
            if (process / 'stat').read_text().split()[21] != identity:
                break
        except FileNotFoundError:
            break
        status_path.write_text(json.dumps(dict(stage='capturing', followed_pid=args.pid,
                                               process_start_ticks=identity), indent=2))
        time.sleep(20)
    root = Path(__file__).resolve().parent
    commands = [('evaluation', 'evaluate_results.py', ['--stage', 'formal']),
                ('distance', 'distance_sensitivity.py', []),
                ('plotting', 'plot_results.py', ['--stage', 'formal']),
                ('reporting', 'generate_report.py', [])]
    for stage, script, options in commands:
        status_path.write_text(json.dumps(dict(stage=stage), indent=2))
        print('POSTPROCESS', stage, flush=True)
        result = subprocess.run([sys.executable, str(root / script), '--output', str(args.output), *options])
        if result.returncode:
            status_path.write_text(json.dumps(dict(stage=stage, status='failed', returncode=result.returncode), indent=2))
            raise RuntimeError('汇总阶段失败，保留现有数据：'+stage)
    status_path.write_text(json.dumps(dict(stage='figure_audit'), indent=2))
    result = subprocess.run([sys.executable, str(root / 'audit_figures.py'), '--figures', str(args.output / 'figures/formal'),
                             '--tools', str(args.figure_tools), '--dependencies', str(root.parent / 'tools/python')])
    status_path.write_text(json.dumps(dict(stage='ready_for_final_manual_audit', figure_audit_returncode=result.returncode), indent=2))
    print('Ready for final manual audit; figure audit:', result.returncode, flush=True)


if __name__ == '__main__':
    main()
