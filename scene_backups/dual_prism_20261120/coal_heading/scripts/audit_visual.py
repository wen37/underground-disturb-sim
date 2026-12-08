#!/usr/bin/env python3
"""核对实际GUI日志与原始消息，导出六工况指标。"""
import argparse
import csv
import json
from pathlib import Path
import numpy as np


def read_run(folder):
    """读取逐消息日志；输入运行目录；返回按类型和时刻索引的数据。"""
    groups = {}
    for line in (folder / 'gui_stream.jsonl').read_text().splitlines():
        row = json.loads(line)
        groups.setdefault(row['kind'], {})[(row.get('run', 0), row.get('stamp_ns', -1))] = row
    return groups


def metrics(rows):
    """计算三维误差；输入有效显示记录；返回毫米统计。"""
    errors = np.array([r['error_mm'] for r in rows if r['valid']])
    return {'n': len(errors), 'bias_xyz_mm': errors.mean(axis=0).tolist(),
            'rmse_3d_mm': float(np.sqrt(np.mean(np.sum(errors ** 2, axis=1)))),
            'max_3d_mm': float(np.linalg.norm(errors, axis=1).max())} if len(errors) else {'n': 0}


def main():
    """核对六组验收及重复运行；输入成果根目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    run = read_run(args.folder / 'run1')
    repeat = read_run(args.folder / 'run2')
    differences, stats_errors = [], []
    cumulative = []
    for key, d in sorted(run['display'].items()):
        tr, obs, est = [run[k][key] for k in ['truth', 'observation', 'estimate']]
        okay = d['truth'] == tr['position'] and d['estimate'] == est['position']
        okay &= d['valid'] == obs['valid'] == est['valid'] and d['reason'] == obs['reason']
        if d['valid']:
            error = (np.array(est['position']) - tr['position']) * 1000
            okay &= bool(np.array_equal(error, d['error_mm']))
            cumulative.append(d)
        if not okay:
            differences.append(key)
        m = metrics(cumulative)
        if m['n'] != d['stats']['n'] or abs(m['rmse_3d_mm'] - d['stats']['rmse']) > 1e-12:
            stats_errors.append(key)
    records = list(run['display'].values())
    groups = {name: [r for r in records if r['phase'].startswith(name)] for name in ['A', 'B', 'C', 'D', 'E']}
    common = set(run['display']) & set(repeat['display'])
    repeat_diff = [key for key in sorted(common) if any(run['display'][key][field] != repeat['display'][key][field]
                   for field in ['truth', 'estimate', 'error_mm', 'valid', 'reason'])]
    invalid = [r for r in records if not r['valid']]
    b = groups['B']
    report = {'raw_display_differences': differences, 'cumulative_stats_differences': stats_errors,
              'phase_metrics': {name: metrics(rows) for name, rows in groups.items()},
              'B_sample_range_s': [b[0]['stamp_ns']/1e9, b[-1]['stamp_ns']/1e9],
              'B_prism_displacement_m': (np.array(b[-1]['truth'])-b[0]['truth']).tolist(),
              'C_offsets_m': sorted(set(r['truth_offset_m'] for r in groups['C'])),
              'invalid_count': len(invalid), 'invalid_first_s': invalid[0]['stamp_ns']/1e9,
              'invalid_last_s': invalid[-1]['stamp_ns']/1e9,
              'recovery_first_s': min(r['stamp_ns']/1e9 for r in records if r['valid'] and r['stamp_ns'] > invalid[-1]['stamp_ns']),
              'invalid_positions_null': all(r['estimate'] is None and r['error_mm'] is None for r in invalid),
              'occluder_names': sorted(set(r['hit'] for r in run['observation'].values() if not r['valid'])),
              'F_common_samples': len(common), 'F_differences': repeat_diff,
              'F_initial_sample_counts': [next(iter(x['display'].values()))['stats']['n'] for x in [run, repeat]],
              'recorded_range_s': [records[0]['stamp_ns']/1e9, records[-1]['stamp_ns']/1e9],
              'video': json.loads((args.folder/'run1/video_metadata.json').read_text())}
    (args.folder/'visual_audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    with (args.folder/'display_samples.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['stamp_ns', 'phase', 'valid', 'truth_x_m', 'truth_y_m', 'truth_z_m',
                         'error_x_mm', 'error_y_mm', 'error_z_mm', 'reason'])
        writer.writerows([r['stamp_ns'], r['phase'], r['valid'], *r['truth'], *(r['error_mm'] or ['', '', '']), r['reason']] for r in records)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
