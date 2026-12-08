"""可复现实验与原始数据保存；解析轨迹和Gazebo轨迹明确区分。"""
import argparse
import copy
import csv
import json
from pathlib import Path
import numpy as np
from measurement import generate_observation, solve_observation, calibration_from_config
from measurement import rotation, cross_track

ROOT = Path(__file__).resolve().parent


def write_csv(path, rows):
    """保存表格；输入路径和字典行；返回无。"""
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def metric(values):
    """计算误差指标；输入一维误差；返回均值、样本标准差、RMSE、P95和最大绝对误差。"""
    a = np.asarray(values, dtype=float)
    if not len(a):
        return None
    return {'mean': float(np.mean(a)), 'std': float(np.std(a, ddof=1)) if len(a) > 1 else 0.,
            'rmse': float(np.sqrt(np.mean(a * a))),
            'p95_abs': float(np.quantile(np.abs(a), .95)), 'max_abs': float(np.max(np.abs(a)))}


def run_case(name, cfg, times, body_at, output, seed, source):
    """执行单次实验；输入配置、时间、真值轨迹函数、目录、种子和来源；返回汇总指标。"""
    folder = output / name / f'seed_{seed:02d}'
    folder.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(seed)
    calibration = calibration_from_config(cfg)
    observations, truths, estimates, evaluated = [], [], [], []
    for index, stamp in enumerate(times):
        # 真值只供传感器模拟与评价，不进入解算器参数。
        body = np.asarray(body_at(stamp))
        prism = body + rotation(cfg['known_body_yaw_rad']) @ cfg['prism_offset_m']
        observation = generate_observation(prism, float(stamp), cfg, rng)
        observations.append({'sequence': index, **observation})
        truths.append({'sequence': index, 'sample_s': stamp,
                       **dict(zip(['body_x', 'body_y', 'body_z'], body)),
                       **dict(zip(['prism_x', 'prism_y', 'prism_z'], prism))})
        result = solve_observation(observation, calibration)
        row = {'sequence': index, 'sample_s': stamp, 'receive_s': observation['receive_s'],
               'valid': observation['valid'], 'reason': observation['reason'],
               'range_error_m': None, 'position_error_m': None, 'x_error_m': None,
               'y_error_m': None, 'cross_track_truth_m': cross_track(body[:2], cfg),
               'cross_track_est_m': None, 'cross_track_error_m': None,
               'receive_time_position_error_m': None}
        est = {'sequence': index, 'x': None, 'y': None, 'z': None}
        if result is not None:
            difference = result['body'] - body
            # 同时保存按采样时刻与接收时刻评价的误差，避免将延迟偷偷消除。
            current_body = np.asarray(body_at(observation['receive_s']))
            row.update(range_error_m=observation['range_m'] - np.linalg.norm(prism - cfg['station_xyz_m']),
                       position_error_m=float(np.linalg.norm(difference[:2])),
                       x_error_m=float(difference[0]), y_error_m=float(difference[1]),
                       cross_track_est_m=cross_track(result['body'][:2], cfg),
                       cross_track_error_m=cross_track(result['body'][:2], cfg) - row['cross_track_truth_m'],
                       receive_time_position_error_m=float(np.linalg.norm(result['body'][:2] - current_body[:2])))
            est.update(dict(zip(['x', 'y', 'z'], result['body'])))
        estimates.append(est)
        evaluated.append(row)
    for filename, rows in [('observations.csv', observations), ('truth.csv', truths),
                           ('estimates.csv', estimates), ('evaluation.csv', evaluated)]:
        write_csv(folder / filename, rows)
    valid = [row for row in evaluated if row['valid']]
    summary = {'name': name, 'seed': seed, 'source': source, 'samples': len(times),
               'valid_samples': len(valid), 'valid_rate': len(valid) / len(times),
               'sample_hz': cfg['sample_hz'], 'latency_s': cfg['latency_s']}
    for key in ['range_error_m', 'position_error_m', 'x_error_m', 'y_error_m',
                'cross_track_error_m', 'receive_time_position_error_m']:
        summary[key] = metric([row[key] for row in valid])
    # 缺测段按实际无效样本计数，不以零坐标补值。
    longest, streak = 0, 0
    for row in evaluated:
        streak = 0 if row['valid'] else streak + 1
        longest = max(longest, streak)
    summary['longest_invalid_interval_s'] = longest / cfg['sample_hz']
    (folder / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    (folder / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


def analytical_suite(output):
    """运行解析轨迹实验；输入输出目录；返回所有独立种子的汇总。"""
    base = json.loads((ROOT / 'config.json').read_text())
    summaries = []
    # 静态距离/高差组，每个种子100个原始观测；重复单位为种子。
    for distance in [5, 10, 20, 40, 60]:
        for height in [0, 1]:
            cfg = copy.deepcopy(base)
            body = np.array([0, 5 + distance + 5.9, 1.8 + height - .585])
            for seed in range(10):
                summaries.append(run_case(f'static_d{distance}_h{height}', cfg,
                    np.arange(100) / 2, lambda t, b=body: b, output, seed, 'analytic_truth'))
    # 五米直线、停走及有意偏移；每次运行保留完整起停段。
    for speed in [.05, .1]:
        for offset in [0, -.1, -.05, .05, .1]:
            duration = 5 / speed
            times = np.arange(0, duration + 10.01, .5)
            for seed in range(10):
                summaries.append(run_case(f'dynamic_v{speed}_offset{offset}', base, times,
                    lambda t, v=speed, d=duration, x=offset: [x, 20 + v * np.clip(t - 5, 0, d), 1.349],
                    output, seed, 'analytic_truth'))
    # 分离测距、测角、外参与延迟的影响，再验证一次显式缺测。
    variants = []
    for sigma in [.001, .002, .005]:
        variants.append((f'range_sigma_{sigma}', {'range_sigma_m': sigma}))
    for sigma in [1, 2, 5]:
        variants.append((f'angle_sigma_{sigma}', {'angle_sigma_arcsec': sigma}))
    variants += [('station_shift_2cm', {'station_est_error_xyz_m': [.02, 0, 0]}),
                 ('station_yaw_0.1deg', {'station_est_yaw_error_rad': float(np.deg2rad(.1))}),
                 ('latency_0.2s', {'latency_s': .2}),
                 ('outage_20_23s', {'outage_s': [[20, 23]]})]
    for name, changes in variants:
        cfg = {**base, **changes}
        for seed in range(10):
            summaries.append(run_case(name, cfg, np.arange(0, 60.01, .5),
                lambda t: [0, 20 + .1 * np.clip(t - 5, 0, 50), 1.349], output, seed, 'analytic_truth'))
    return summaries


def gazebo_replay(truth_path, output):
    """对Gazebo记录生成角距并独立解算；输入真值CSV和目录；返回汇总。"""
    cfg = json.loads((ROOT / 'config.json').read_text())
    data = np.genfromtxt(truth_path, delimiter=',', names=True)
    if len(data) < 100 or not np.all(np.diff(data['time_s']) > 0):
        raise ValueError('Gazebo真值帧不足或时间不严格递增')
    times = np.arange(np.ceil(data['time_s'][0] * 2) / 2, data['time_s'][-1], .5)
    def body_at(stamp):
        """插值原生时间戳真值；输入秒；返回三维坐标。"""
        return [np.interp(stamp, data['time_s'], data[k]) for k in ['x', 'y', 'z']]
    result = []
    for seed in range(10):
        result.append(run_case('gazebo_dynamic', cfg, times, body_at, output, seed, 'gazebo_p3d_replay'))
    return result


if __name__ == '__main__':
    # 输出目录必须新建，避免覆盖已有实验记录。
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--gazebo-truth', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    results = gazebo_replay(args.gazebo_truth, args.output) if args.gazebo_truth else analytical_suite(args.output)
    (args.output / 'all_summaries.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(json.dumps({'output': str(args.output), 'runs': len(results)}, ensure_ascii=False))
