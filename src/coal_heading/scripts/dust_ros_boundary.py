#!/usr/bin/env python3
"""通过真实ROS消息测试安装后的适配节点边界，不调用生产适配器。"""
import argparse
import copy
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import rclpy
from std_msgs.msg import String
from ament_index_python.packages import get_package_share_directory, get_package_prefix


def main():
    """依次测试坏配置和原始输入；输入新输出目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(exist_ok=False)
    share = Path(get_package_share_directory('coal_face_sim'))
    executable = Path(get_package_prefix('coal_face_sim'))/'lib/coal_face_sim/dust_observer.py'
    base = json.loads((share/'config/dust/fixed.json').read_text())
    raw = {'stamp_ns': 1000000000, 'frame_id': 'station', 'target_id': 'prism_optical_center', 'units': 'm,rad',
           'valid': True, 'noise': False, 'reason': '', 'hit': '', 'range_m': 20., 'ideal_range_m': 20.,
           'azimuth_rad': 1., 'elevation_rad': 0.}
    cases = []
    for name, changes, expected in [
            ('zero_phi', {'phi': [0]*8}, 'DUST_INPUT_INVALID'),
            ('negative_phi', {'phi': [-1, 2, 0, 0, 0, 0, 0, 0]}, 'DUST_INPUT_INVALID'),
            ('non_numeric_phi', {'phi': ['NaN']*8}, 'DUST_INPUT_INVALID'),
            ('negative_concentration', {'concentration_mg_m3': -1}, 'DUST_INPUT_INVALID'),
            ('missing_concentration', {'concentration_mg_m3': None}, 'DUST_INPUT_MISSING'),
            ('expired_concentration', {'valid_until_s': .5}, 'DUST_INPUT_MISSING'),
            ('policy_rejection', {'policy': {}}, 'DUST_OUT_OF_DOMAIN'),
            ('no_lock', {'concentration_mg_m3': 700}, 'DUST_NO_LOCK')]:
        cfg = copy.deepcopy(base)
        cfg.update(changes)
        cases.append((name, cfg, raw.copy(), expected))
    cases.append(('invalid_distance', base, dict(raw, ideal_range_m=0), 'DUST_INPUT_INVALID'))
    cases.append(('invalid_final_range', base, dict(raw, range_m=1e-12), 'DUST_MODEL_INVALID'))
    cfg = dict(base, concentration_mg_m3=700)
    cases.append(('occlusion_priority', cfg, dict(raw, valid=False, reason='OCCLUDED', range_m=None, azimuth_rad=None, elevation_rad=None), 'OCCLUDED'))
    os.environ['ROS_DOMAIN_ID'] = '164'
    rclpy.init()
    node = rclpy.create_node('dust_boundary_test')
    received = []
    node.create_subscription(String, '/total_station/observation', lambda msg: received.append(json.loads(msg.data)), 100)
    publisher = node.create_publisher(String, '/total_station/raw_observation', 100)
    results = []
    with (out/'runtime.log').open('w') as log:
        for name, config, input_data, expected in cases:
            path = out/f'{name}.json'
            path.write_text(json.dumps(config, allow_nan=False, indent=2))
            proc = subprocess.Popen([str(executable), '--config', str(path)], stdout=log, stderr=log, start_new_session=True)
            try:
                received.clear()
                deadline = time.monotonic()+15
                while not received and time.monotonic() < deadline:
                    publisher.publish(String(data=json.dumps(input_data, allow_nan=False)))
                    rclpy.spin_once(node, timeout_sec=.1)
                    if proc.poll() is not None:
                        raise RuntimeError(name+'节点意外退出')
                if not received:
                    raise RuntimeError(name+'未收到响应')
                answer = received[-1]
                passed = not answer['valid'] and answer['reason'] == expected and all(answer[k] is None for k in ['range_m', 'azimuth_rad', 'elevation_rad'])
                json.dumps(answer, allow_nan=False)
                results.append({'case': name, 'passed': passed, 'expected': expected, 'actual': answer})
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGINT)
                    proc.wait(timeout=5)
                # 清空前一实例的已入队消息，下一配置使用不同采样时刻。
                for _ in range(20):
                    rclpy.spin_once(node, timeout_sec=.01)
    node.destroy_node()
    rclpy.shutdown()
    (out/'summary.json').write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False))
    print(json.dumps({'passed': all(r['passed'] for r in results), 'cases': len(results)}, ensure_ascii=False))
    if not all(r['passed'] for r in results):
        raise RuntimeError('ROS边界检查失败')


if __name__ == '__main__':
    main()
