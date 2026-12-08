"""通过真实ROS节点回放同一批输入，验收v3双路接口。"""
import csv
import gzip
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time

import rclpy
from std_msgs.msg import String
from ament_index_python.packages import get_package_share_directory, get_package_prefix


def write_csv(path, rows):
    """保存结构化结果；输入路径和字典列表；无返回值。"""
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def independent_bias(root, concentration, distance):
    """从交接CSV独立复算偏差；输入原包、浓度、距离；返回米偏差。"""
    def read(name):
        """读取标定表；输入文件名；返回行列表。"""
        with (root / name).open(encoding='utf-8-sig') as stream:
            return list(csv.DictReader(stream))
    def norm(name):
        """统一粒径标识；输入字符串；返回规范标识。"""
        return name.replace('–', '-').replace('—', '-')
    models = {norm(r['label']): r for r in read('selected_binwise_models.csv')}
    calibration = {}
    for row in read('bin_concentration_calibration.csv'):
        calibration.setdefault(norm(row['size_um']), []).append((float(row['concentration_mg_m3']), float(row['mass_g'])))
    total = 0.0
    for row in read('rosin_rammler_mass_fractions.csv'):
        name = norm(row['label'])
        if name not in models:
            continue
        c = concentration * float(row['mass_fraction_full'])
        points = sorted(calibration[name])
        if c > points[-1][0]:
            raise ValueError('超出标定范围')
        if c <= points[0][0]:
            mass = c * points[0][1] / points[0][0]
        else:
            for (c0, m0), (c1, m1) in zip(points, points[1:]):
                if c <= c1:
                    mass = m0 + (c - c0) * (m1 - m0) / (c1 - c0)
                    break
        model = models[name]
        total += (float(model['amplitude']) * mass ** float(model['exponent']) if model['amplitude']
                  else float(model['slope']) * max(0.0, mass - float(model['threshold_g'])))
    return -total / 1000 * distance / 8.149


def main():
    """执行双路回放验收；输入命令行输出根目录；无返回值。"""
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--retry', action='store_true', help='归档原验收结果后重新验证')
    args = parser.parse_args()
    out = args.output / 'results/experiment_a_extension'
    if out.exists() and args.retry:
        out.rename(out.with_name('experiment_a_previous_'+str(time.time_ns())))
    out.mkdir(exist_ok=False)
    share = Path(get_package_share_directory('coal_face_sim'))
    exe = Path(get_package_prefix('coal_face_sim')) / 'lib/coal_face_sim/dust_observer.py'
    inputs = [[], []]
    topics = ['/total_station/raw_observation', '/total_station/prism2/raw_observation']
    outputs = ['/total_station/observation', '/total_station/prism2/observation']
    with gzip.open(args.output / 'results/a_probe/raw.jsonl.gz', 'rt') as stream:
        for line in stream:
            row = json.loads(line)
            if row['topic'] in topics and 2e9 <= row['stamp_ns'] < 12e9:
                inputs[topics.index(row['topic'])].append(row['message'])
    assert all(len(rows) == 100 for rows in inputs), '回放输入不完整'
    # 保留原有采样，并追加受控遮挡与时钟回退，明确不冒充实体遮挡。
    for rows in inputs:
        rows.append(dict(rows[-1], stamp_ns=12_000_000_000, valid=False, reason='OCCLUDED',
                         range_m=None, azimuth_rad=None, elevation_rad=None))
        rows.append(dict(rows[0], stamp_ns=1_000_000_000))
    os.environ['ROS_DOMAIN_ID'] = '171'
    rclpy.init()
    node = rclpy.create_node('v3_integration_validator')
    received = [{}, {}]
    for i, topic in enumerate(outputs):
        node.create_subscription(String, topic, lambda msg, k=i: received[k].update({json.loads(msg.data)['stamp_ns']: json.loads(msg.data)}), 1000)
    pubs = [node.create_publisher(String, topic, 1000) for topic in topics]
    checks, pairs, graph = [], [], {}
    try:
        for case, enabled, concentration in [('A3_c100', True, 100), ('A4_c300', True, 300), ('A5_c800', True, 800), ('A6_c1000', True, 1000), ('A7_c1500', True, 1500)]:
            cfg = dict(enabled=enabled, concentration_mode='fixed', concentration_mg_m3=concentration,
                       policy=dict(allow_range_scaling=True, allow_device_transfer=True))
            config = out / (case + '.json')
            config.write_text(json.dumps(cfg, indent=2))
            processes = []
            with (out / (case + '.log')).open('w') as log:
                try:
                    for i in range(2):
                        command = [str(exe), '--module-dir', str(share / 'dust/lidar_v3'), '--config', str(config),
                                   '--ros-args', '-r', '__node:=a_dust_'+str(i)]
                        if i:
                            command += ['-r', topics[0]+':='+topics[1], '-r', outputs[0]+':='+outputs[1],
                                        '-r', '/dust/diagnostic:=/dust/prism2/diagnostic']
                        processes.append(subprocess.Popen(command, stdout=log, stderr=log, start_new_session=True))
                    deadline = time.monotonic() + 30
                    while time.monotonic() < deadline:
                        rclpy.spin_once(node, timeout_sec=.1)
                        if all(node.count_publishers(t) == 1 and node.count_subscribers(r) == 1 for t, r in zip(outputs, topics)):
                            break
                    else:
                        raise RuntimeError('节点就绪或发布者唯一性失败')
                    received = [{}, {}]
                    graph[case] = {t: [info.node_name for info in node.get_publishers_info_by_topic(t)] for t in outputs}
                    for a, b in zip(*inputs):
                        for i, raw in enumerate((a, b)):
                            pubs[i].publish(String(data=json.dumps(raw, allow_nan=False)))
                        deadline = time.monotonic() + 3
                        while time.monotonic() < deadline and not all(raw['stamp_ns'] in received[i] for i, raw in enumerate((a, b))):
                            rclpy.spin_once(node, timeout_sec=.01)
                    for i, rows in enumerate(inputs):
                        for raw in rows:
                            obs = received[i].get(raw['stamp_ns'])
                            assert obs is not None, '未收到回放结果'
                            bias = independent_bias(share / 'dust/lidar_v3/upstream', concentration, raw['ideal_range_m']) if enabled else 0.0
                            residual = obs['range_m'] - raw['range_m'] - bias if raw['valid'] else None
                            passed = (obs['stamp_ns'] == raw['stamp_ns'] and obs['target_id'] == raw['target_id']
                                      and obs['azimuth_rad'] == raw['azimuth_rad'] and obs['elevation_rad'] == raw['elevation_rad']
                                      and obs['noise'] == raw['noise'] and 'ideal_range_m' not in json.dumps(obs)
                                      and obs['valid'] == raw['valid'] and (abs(residual) <= 1e-10 if raw['valid'] else obs['reason'] == 'OCCLUDED'))
                            pairs.append(dict(concentration_mg_m3=concentration, expected_range_m=raw['range_m']+bias if raw['valid'] else None, difference_m=obs['range_m']-(raw['range_m']+bias) if raw['valid'] else None, case=case, prism=i+1, stamp_ns=raw['stamp_ns'], target_id=raw['target_id'],
                                              raw_range_m=raw['range_m'], output_range_m=obs['range_m'], independent_bias_m=bias,
                                              residual_m=residual, valid=raw['valid'], passed=passed))
                    (out / (case + '_ros_outputs.json')).write_text(json.dumps(received, ensure_ascii=False, indent=2))
                    subset = [p for p in pairs if p['case'] == case]
                    checks.append(dict(check=case+'_same_input_dual_prism', samples=len(subset),
                                       max_residual_m=max(abs(p['residual_m']) for p in subset if p['valid']),
                                       passed=all(p['passed'] for p in subset), method='真实ROS回放；包含受控遮挡和时间回退'))
                finally:
                    for proc in processes:
                        if proc.poll() is None:
                            os.killpg(proc.pid, signal.SIGINT)
                            proc.wait(timeout=10)
                    until = time.monotonic()+2
                    while time.monotonic() < until:
                        rclpy.spin_once(node, timeout_sec=.05)
        live = json.loads((args.output / 'results/a_probe/manifest.json').read_text())
        allowed = set(outputs + ['/inclinometer/observation'])
        isolated = {item[0] for item in live['solver_subscriptions']} == allowed
        unique = all(len(live['graph'][t]['publishers']) == 1 for t in outputs)
        checks.extend([dict(check='live_solver_truth_isolation', samples=3, max_residual_m=0, passed=isolated, method='实际Gazebo运行ROS图'),
                       dict(check='live_unique_publishers', samples=2, max_residual_m=0, passed=unique, method='实际Gazebo运行ROS图')])
        write_csv(out / 'integration_checks.csv', checks)
        write_csv(out / 'paired_observations.csv', pairs)
        write_csv(out / 'integration_residuals.csv', [p for p in pairs if p['valid']])
        (out / 'publisher_check.txt').write_text(json.dumps(dict(replay=graph, gazebo=live['graph']), indent=2))
        passed = all(c['passed'] for c in checks)
        (out / 'gate.json').write_text(json.dumps(dict(passed=passed, checks=checks), ensure_ascii=False, indent=2))
        (args.output / 'reports/experiment_a_extension_report.md').write_text('# 实验A接入验收\n\n' + '\n'.join(
            f"- {c['check']}: {c['passed']}; 样本{c['samples']}；最大残差{c['max_residual_m']:.3g} m；{c['method']}" for c in checks)
            + '\n\n通过受控ROS消息测试遮挡保护，未将其表述为实体挡板实验。原始噪声保持由逐消息raw+独立偏差恒等式验证。公开字段检查覆盖全部回放消息。\n')
        assert passed, '实验A未通过'
        print('A PASS', json.dumps(checks, ensure_ascii=False), flush=True)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
