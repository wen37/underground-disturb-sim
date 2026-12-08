#!/usr/bin/env python3
"""离线检查双棱镜数据完整性、时间对齐及无噪声几何闭合。"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import numpy as np


def position(message):
    """提取点消息坐标；输入PointStamped字典；返回三维数组。"""
    return np.array([message['point'][axis] for axis in 'xyz'])


def main():
    """校验采集目录并写报告；输入命令行采集目录；返回无。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    meta = json.loads((args.run/'manifest.json').read_text())
    cfg = json.loads((args.run/'snapshot/config/heading_reference.json').read_text())
    data, duplicates = {}, Counter()
    # 仅使用预先规定的60秒统计窗，保留每一条原始数据供追溯。
    for line in (args.run/'raw_messages.jsonl').read_text().splitlines():
        row = json.loads(line)
        stamp = row['stamp_ns']
        if not meta['window_ns'][0] <= stamp <= meta['window_ns'][1]:
            continue
        topic = row['topic']
        table = data.setdefault(topic, {})
        duplicates[topic] += int(stamp in table)
        message = row['message']
        table[stamp] = json.loads(message['data']) if 'data' in message else message
    expected = set(range(100000000, 60000000001, 100000000))
    required = ['/prism/truth', '/prism2/truth', '/total_station/observation',
                '/total_station/prism2/observation', '/inclinometer/observation', '/body/estimate',
                '/total_station/raw_observation', '/total_station/prism2/raw_observation']
    report = {'counts': {t: len(v) for t, v in data.items()},
              'missing_stamps': {t: len(expected-set(data.get(t, {}))) for t in required},
              'duplicates': dict(duplicates), 'max_errors_m': {}}
    failures = []
    if any(report['missing_stamps'].values()) or any(duplicates.values()):
        failures.append('MISSING_OR_DUPLICATE_SAMPLES')
    common = expected.intersection(*(set(data.get(t, {})) for t in required), set(data.get('/ground_truth', {})))
    report['fully_matched_samples'] = len(common)
    if common != expected:
        failures.append('INCOMPLETE_EXACT_TIME_MATCH')
    errors = {'prism1_angle_range': [], 'prism2_angle_range': [], 'prism1_rigid_offset': [],
              'prism2_rigid_offset': [], 'body_position': []}
    # 使用Gazebo姿态四元数独立验证链接位置，禁止用位置解算结果构造真值。
    for stamp in sorted(common):
        gt = data['/ground_truth'][stamp]['pose']['pose']
        body = np.array([gt['position'][a] for a in 'xyz'])
        q = gt['orientation']
        x, y, z, w = [q[a] for a in 'xyzw']
        matrix = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                           [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                           [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
        for index, truth_topic, obs_topic, target, offset in [
            (1, '/prism/truth', '/total_station/observation', 'prism_optical_center', 'prism_offset_m'),
            (2, '/prism2/truth', '/total_station/prism2/observation', 'prism_front_optical_center', 'prism_front_offset_m')]:
            truth = data[truth_topic][stamp]
            obs = data[obs_topic][stamp]
            assert truth['header']['frame_id'] == 'world'
            assert obs['valid'] and obs['target_id'] == target
            assert not obs['noise'] and not obs['dust']['enabled'], '本检查要求无噪声基线'
            a, e, d = obs['azimuth_rad']+cfg['station_yaw_rad'], obs['elevation_rad'], obs['range_m']
            estimate = np.array(cfg['station_xyz_m'])+d*np.array([math.cos(e)*math.cos(a), math.cos(e)*math.sin(a), math.sin(e)])
            errors[f'prism{index}_angle_range'].append(float(np.linalg.norm(estimate-position(truth))))
            errors[f'prism{index}_rigid_offset'].append(float(np.linalg.norm(body+matrix@cfg[offset]-position(truth))))
        estimate = data['/body/estimate'][stamp]
        assert estimate['valid']
        errors['body_position'].append(float(np.linalg.norm(np.array(estimate['position'])-body)))
    report['max_errors_m'] = {name: max(values, default=None) for name, values in errors.items()}
    if any(v is None or v > 1e-8 for v in report['max_errors_m'].values()):
        failures.append('GEOMETRY_MISMATCH')
    subscriptions = {t for t, _ in meta['solver_subscriptions']}
    if subscriptions.intersection(['/ground_truth', '/prism/truth', '/prism2/truth']):
        failures.append('TRUTH_USED_BY_SOLVER')
    if not {'/total_station/observation', '/total_station/prism2/observation', '/inclinometer/observation'} <= subscriptions:
        failures.append('MISSING_SOLVER_SUBSCRIPTION')
    report.update(passed=not failures, failures=failures, solver_subscriptions=sorted(subscriptions))
    (args.run/'interface_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
