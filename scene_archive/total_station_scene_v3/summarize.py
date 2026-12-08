"""回读结果，按工况和独立种子汇总，并核验实时链路。"""
import argparse
import csv
import json
from pathlib import Path
import numpy as np


def summarize(analytic, live, output):
    """汇总已有数据；输入解析、实时与报告目录；返回报告字典。"""
    runs = json.loads((analytic / 'all_summaries.json').read_text())
    aggregates = {}
    for name in sorted({s['name'] for s in runs}):
        group = [s for s in runs if s['name'] == name]
        aggregates[name] = {'seeds': len(group)}
        for key in ['range_error_m', 'position_error_m', 'cross_track_error_m',
                    'receive_time_position_error_m']:
            values = [s[key]['rmse'] for s in group]
            aggregates[name][key] = {'mean_seed_rmse_m': float(np.mean(values)),
                                    'std_seed_rmse_m': float(np.std(values, ddof=1))}
    # 分阶段保留起停附近数据，不删除运动边界上的观测。
    phases, signed_checks = [], []
    for folder in sorted(analytic.glob('dynamic_*/seed_*')):
        speed = float(folder.parent.name.split('_v')[1].split('_')[0])
        travel_end = 5 + 5 / speed
        with (folder / 'evaluation.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        for label, low, high in [('initial_stop', 0, 5), ('travel', 5, travel_end),
                                 ('final_stop', travel_end, float('inf'))]:
            values = [float(row['position_error_m']) for row in rows
                      if low <= float(row['sample_s']) < high and row['valid'] == 'True']
            phases.append({'case': folder.parent.name, 'seed': folder.name, 'phase': label,
                           'count': len(values), 'rmse_m': float(np.sqrt(np.mean(np.square(values))))})
        offset = float(folder.parent.name.split('_offset')[1])
        if offset:
            signed_checks.append(all(float(row['cross_track_est_m']) * offset > 0 for row in rows))
    # 实时输出只与P3D真值在原生采样时间配对；记录误差而非预设工程通过阈值。
    estimates = json.loads((live / 'live_estimates.json').read_text())
    truth = np.genfromtxt(live / 'gazebo_truth.csv', delimiter=',', names=True)
    errors = []
    for row in estimates:
        if not row['valid']:
            continue
        expected = [np.interp(row['sample_s'], truth['time_s'], truth[k]) for k in ['x', 'y']]
        errors.append(float(np.linalg.norm(np.array([row['body_x_m'], row['body_y_m']]) - expected)))
    outages = [s for s in runs if s['name'] == 'outage_20_23s']
    assert all(s['samples'] - s['valid_samples'] == 6 for s in outages)
    assert all(s['longest_invalid_interval_s'] == 3 for s in outages)
    assert all(signed_checks)
    capture = json.loads((live / 'capture_validation.json').read_text())
    assert capture['passed'] and len(errors) >= 110
    result = {'aggregates': aggregates, 'phase_results': phases,
              'checks': {'offset_sign_all_correct': all(signed_checks),
                         'explicit_outage_six_invalid_samples': True, 'live_capture_passed': True},
              'live': {'estimate_count': len(errors), 'position_rmse_m': float(np.sqrt(np.mean(np.square(errors)))),
                       'position_p95_m': float(np.quantile(errors, .95)), 'capture': capture}}
    (output / 'results_summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps({'checks': result['checks'], 'live': result['live'],
                      'baseline': aggregates['dynamic_v0.1_offset0'],
                      'delayed': aggregates['latency_0.2s']}, ensure_ascii=False, indent=2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--analytic', type=Path, required=True)
    parser.add_argument('--live', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    summarize(args.analytic, args.live, args.output)
