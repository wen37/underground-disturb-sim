#!/usr/bin/env python3
"""在真实Gazebo观测链路上验证路线判断，真值仅用于离线评价。"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def main():
    """运行已有场景并核对路线判断；输入新成果目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]
    (out/'route_config.json').write_text((root/'config/heading_route.json').read_text())
    env = os.environ.copy()
    env['ROS_DOMAIN_ID'] = '160'
    with (out/'monitor.log').open('w') as log:
        monitor = subprocess.Popen(['python3', str(root/'scripts/route_monitor.py'), '--config',
                                    str(root/'config/heading_route.json'), '--output', str(out/'route_status.jsonl')],
                                   env=env, stdout=log, stderr=log, start_new_session=True)
        try:
            time.sleep(2)
            with (out/'regression.log').open('w') as regression:
                subprocess.run(['python3', str(root/'scripts/acceptance_check.py'), '--output', str(out/'gazebo')],
                               env=env, stdout=regression, stderr=regression, check=True)
        finally:
            os.killpg(monitor.pid, signal.SIGINT)
            monitor.wait(timeout=10)
    # 真值仅在实验结束后评价判断，不能流入在线监测节点。
    records = [json.loads(line) for line in (out/'route_status.jsonl').read_text().splitlines()]
    rows = {r['stamp_ns']: r for r in records if r['reason'] != 'DATA_TIMEOUT' and 1000000000 <= r['stamp_ns'] < 100000000000}
    counts, failures = {}, []
    for ns, row in rows.items():
        t = ns/1e9
        expected = 'UNKNOWN' if 91 <= t < 96 else 'OFF_ROUTE_LEFT' if 2 <= t < 4 else 'OFF_ROUTE_RIGHT' if 4 <= t < 6 else 'ON_ROUTE'
        counts[row['status']] = counts.get(row['status'], 0)+1
        if row['status'] != expected:
            failures.append({'stamp_ns': ns, 'expected': expected, 'actual': row['status']})
        if expected == 'UNKNOWN' and (row['valid'] or row['cross_track_m'] is not None):
            failures.append({'stamp_ns': ns, 'error': '无效测量仍有有效偏差'})
    summary = {'passed': len(rows) == 990 and not failures, 'samples': len(rows), 'status_counts': counts,
               'mismatches': failures, 'threshold_m': .05,
               'limits': '固定已知机身姿态；50mm仅为测试阈值；无控制纠偏；在线判断不读真值'}
    (out/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not summary['passed']:
        raise RuntimeError('路线监测验证未通过')


if __name__ == '__main__':
    main()
