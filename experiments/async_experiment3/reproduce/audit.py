"""独立验证交替时序、同刻几何和规定运动。"""
import csv
import gzip
import json
import math
from pathlib import Path
import sys


def xyz(message):
    """提取坐标；输入PointStamped或Odometry字典；返回XYZ列表。"""
    p = message.get('point', message.get('pose', {}).get('pose', {}).get('position'))
    return [p[a] for a in 'xyz']


def audit(run):
    """审核单次原始采集；输入运行目录；返回报告和逐条观测。"""
    records = [json.loads(line) for line in gzip.open(run/'raw.jsonl.gz', 'rt')]
    topics = {}
    for row in records:
        topics.setdefault(row['topic'], []).append(row)
    obs_topics = ['/total_station/observation', '/total_station/prism2/observation']
    observations = sorted([dict(row, target_index=i+1) for i, topic in enumerate(obs_topics)
                           for row in topics.get(topic, [])], key=lambda r: r['stamp_ns'])
    expected = list(range(100000000, 60000000001, 2400000000))
    checks = {'count': len(observations) == 25,
              'schedule': [r['stamp_ns'] for r in observations] == expected,
              'alternation': [r['target_index'] for r in observations] == [k % 2 + 1 for k in range(25)],
              'clock_recorded': bool(topics.get('/clock'))}
    diagnostic = [r['message'] for r in topics.get('/experiment/async_diagnostic', [])]
    checks['diagnostics'] = len(diagnostic) == 25 and all(r['event'] == 'sample' for r in diagnostic)
    manifest = json.loads((run/'manifest.json').read_text())
    checks['single_publisher'] = all(manifest['publisher_counts'][t] == 1 for t in obs_topics)
    rows = []
    previous = {}
    c, s = math.cos(.35), math.sin(.35)
    # 使用独立角距反算与直接发布的光学中心真值比较。
    for k, row in enumerate(observations):
        i, ns, obs = row['target_index'], row['stamp_ns'], row['message']
        truth_topic = '/prism/truth' if i == 1 else '/prism2/truth'
        matches = [v for v in topics[truth_topic] if v['stamp_ns'] == ns]
        assert len(matches) == 1, f'真值匹配失败 {i} {ns}'
        truth = xyz(matches[0]['message'])
        d, a, e = [obs[f] for f in ['range_m', 'azimuth_rad', 'elevation_rad']]
        x, y, z = d*math.cos(e)*math.cos(a), d*math.cos(e)*math.sin(a), d*math.sin(e)
        estimate = [-1.9+c*x-s*y, 60+s*x+c*y, 2.1+z]
        residual = [u-v for u, v in zip(estimate, truth)]
        same_gap = (ns-previous[i])/1e9 if i in previous else None
        previous[i] = ns
        rows.append(dict(run_id=run.name, sequence_id=k, target_index=i, target_id=obs['target_id'],
                         stamp_ns=ns, time_s=ns/1e9, range_m=d, azimuth_rad=a, elevation_rad=e,
                         valid=obs['valid'], reason=obs['reason'], truth_stamp_ns=matches[0]['stamp_ns'],
                         pair_dt_ns=0, adjacent_dt_s=(ns-observations[k-1]['stamp_ns'])/1e9 if k else None,
                         same_target_dt_s=same_gap, estimate_x=estimate[0], estimate_y=estimate[1], estimate_z=estimate[2],
                         truth_x=truth[0], truth_y=truth[1], truth_z=truth[2],
                         dx=residual[0], dy=residual[1], dz=residual[2], error_3d_m=math.sqrt(sum(v*v for v in residual))))
    checks['geometry'] = all(r['error_3d_m'] < 1e-8 for r in rows)
    checks['valid_no_noise'] = all(r['message']['valid'] and not r['message']['noise'] and not r['message']['dust']['enabled'] for r in observations)
    checks['same_target_period'] = all(r['same_target_dt_s'] in [None, 4.8] for r in rows)
    # 逐帧验证机身运动，单独计算同刻机身位移而非棱镜间差值。
    body = {r['stamp_ns']: xyz(r['message']) for r in topics['/ground_truth']}
    trajectory_errors = []
    for ns, p in body.items():
        y = 85 if manifest['static'] else 85+.1*min(50, max(0, ns/1e9-5))
        trajectory_errors.append(math.dist(p, [0, y, .001]))
    checks['trajectory'] = max(trajectory_errors) < 1e-8
    displacements = []
    for stride in [1, 2]:
        for left, right in zip(expected, expected[stride:]):
            if 5e9 <= left and right < 55e9:
                dy = body[right][1]-body[left][1]
                wanted = 0 if manifest['static'] else .24*stride
                displacements.append({'start_ns': left, 'end_ns': right, 'dy_m': dy, 'expected_m': wanted})
    checks['displacement'] = all(abs(r['dy_m']-r['expected_m']) < 1e-8 for r in displacements)
    report = {'run_id': run.name, 'checks': checks, 'passed': all(checks.values()),
              'counts': [sum(r['target_index'] == i for r in rows) for i in [1, 2]],
              'max_error_m': [max(r['error_3d_m'] for r in rows if r['target_index'] == i) for i in [1, 2]],
              'trajectory_max_error_m': max(trajectory_errors), 'displacements': displacements}
    (run/'audit.json').write_text(json.dumps(report, indent=2))
    with (run/'observations.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(report, ensure_ascii=False))
    return report, rows


if __name__ == '__main__':
    audit(Path(sys.argv[1]))
