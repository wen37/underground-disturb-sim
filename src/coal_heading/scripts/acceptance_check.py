"""执行几何验收与四阶段实时测量一致性测试。"""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import numpy as np
import rclpy
from geometry_msgs.msg import PointStamped
from std_msgs.msg import String


def intersects(triangles, center, half):
    """按13轴分离轴定理判定三角形与轴对齐盒相交；输入三角网格和盒体；返回数量。"""
    t = triangles - center
    alive = np.all(t.max(axis=1) >= -half + 1e-8, axis=1) & np.all(t.min(axis=1) <= half - 1e-8, axis=1)
    t = t[alive]
    if not len(t):
        return 0
    edges = [t[:, 1] - t[:, 0], t[:, 2] - t[:, 1], t[:, 0] - t[:, 2]]
    axes = [np.cross(edges[0], edges[1])]
    for edge in edges:
        for direction in np.eye(3):
            axes.append(np.cross(edge, direction))
    valid = np.ones(len(t), dtype=bool)
    for axis in axes:
        projection = np.sum(t * axis[:, None, :], axis=2)
        radius = np.sum(np.abs(axis) * half, axis=1)
        nonzero = np.linalg.norm(axis, axis=1) > 1e-12
        separated = (projection.min(axis=1) > radius + 1e-8) | (projection.max(axis=1) < -radius - 1e-8)
        valid &= ~(nonzero & separated)
    return int(valid.sum())


def geometry_audit(root):
    """检查验收轨迹完整扫掠包络和静态设备；输入源码目录；返回审计字典。"""
    sys.path.insert(0, str(root / 'scenarios/coal_face_v1/tools'))
    from measure_clearance import collision_triangles, Rays
    models = root / 'scenarios/coal_face_v1/models'
    local = collision_triangles(models / 'subt_tunnel_tile_5', models)
    walls = np.concatenate([local + [0, 10 + 20 * i, 0] for i in range(10)])
    cfg = json.loads((root / 'config/heading_reference.json').read_text())
    boxes = []
    # 固定姿态且X/Y均有界，扫掠包络覆盖所有静态点和完整连续运动。
    for name, xyz, size, _ in cfg['parts']:
        center = np.array(xyz) + [0, 40, .001]
        half = np.array(size) / 2 + [.1, 10, 0]
        boxes.append((name, center, half, 'machine'))
    boxes.append(('prism_housing', np.array([0, 34.75, 2.151]), np.array([.14625, 10.04625, .0825]), 'machine'))
    tree = ET.parse(root / 'worlds/heading_200m.sdf')
    for name in ['ebz200h', 'ts16_station', 'backsight']:
        m = tree.find(f".//model[@name='{name}']")
        origin = np.fromstring(m.findtext('pose'), sep=' ')[:3]
        for link, visual in [(link, visual) for link in m.findall('link') for visual in link.findall('visual')]:
            pose = np.fromstring(visual.findtext('pose', '0 0 0 0 0 0'), sep=' ')
            geometry = visual.find('geometry')
            if geometry.find('box') is not None:
                half = np.fromstring(geometry.findtext('box/size'), sep=' ') / 2
            elif geometry.find('sphere') is not None:
                half = np.repeat(float(geometry.findtext('sphere/radius')), 3)
            elif geometry.find('cylinder') is not None:
                half = np.array([float(geometry.findtext('cylinder/radius'))]*2+[float(geometry.findtext('cylinder/length'))/2])
            else:
                raise RuntimeError('未支持的显示几何，不能跳过干涉检查')
            # 将旋转外观的局部包围盒变换为保守世界轴对齐包围盒。
            r, p, y = pose[3:]
            rx = np.array([[1,0,0],[0,math.cos(r),-math.sin(r)],[0,math.sin(r),math.cos(r)]])
            ry = np.array([[math.cos(p),0,math.sin(p)],[0,1,0],[-math.sin(p),0,math.cos(p)]])
            rz = np.array([[math.cos(y),-math.sin(y),0],[math.sin(y),math.cos(y),0],[0,0,1]])
            half = np.abs(rz@ry@rx)@half
            center = origin + pose[:3] + np.fromstring(link.findtext('pose', '0 0 0 0 0 0'), sep=' ')[:3]
            group = name
            if name == 'ebz200h':
                center += [0, 10, 0]
                half += [.1, 10, 0]
                group = 'machine'
            boxes.append((name + '/' + visual.get('name'), center, half, group))
    boxes.append(('occlusion_panel_active', np.array([-.94, 20, 1.2]), np.array([.5, .1, 1.2]), 'panel'))
    records = []
    for name, center, half, group in boxes:
        # 地板只允许安装支架的接触面；将接触容差内下表面上移0.6毫米。
        lo, hi = center - half, center + half
        if abs(lo[2]) < .001:
            lo[2] = .0011
        adjusted = (lo + hi) / 2
        count = intersects(walls, adjusted, (hi - lo) / 2)
        records.append({'name': name, 'wall_intersecting_triangles': count})
    pairs = []
    for i, (name, center, half, group) in enumerate(boxes):
        for n2, c2, h2, g2 in boxes[i + 1:]:
            if group == g2:
                continue
            if np.all(np.minimum(center + half, c2 + h2) - np.maximum(center - half, c2 - h2) > 1e-7):
                pairs.append([name, n2])
    return {'passed': all(r['wall_intersecting_triangles'] == 0 for r in records) and not pairs,
            'boxes': records, 'cross_object_overlaps': pairs,
            'scope': '当前固定姿态，X=-0.1..0.1m、Y=30..50m的连续扫掠包络；支架接地面允许0.6mm接触容差',
            'excluded': '同一设备刚性部件装配交叠、末端封墙与巷道接合、停放在巷道外的测试挡板；不代表任意姿态或动力学验证'}


def stats(error):
    """计算三维及分轴误差；输入米单位误差数组；返回毫米统计。"""
    e = np.asarray(error) * 1000
    lengths = np.linalg.norm(e, axis=1)
    return {'n': len(e), 'bias_xyz_mm': np.mean(e, axis=0).tolist(),
            'rmse_xyz_mm': np.sqrt(np.mean(e * e, axis=0)).tolist(),
            'rmse_3d_mm': float(np.sqrt(np.mean(lengths ** 2))),
            'max_3d_mm': float(lengths.max())}


def main():
    """运行实时验收并保存原始消息；入参为新输出目录；失败时返回非零。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]
    geometry = geometry_audit(root)
    (out / 'geometry_audit.json').write_text(json.dumps(geometry, ensure_ascii=False, indent=2))
    print('几何检查:', json.dumps(geometry, ensure_ascii=False), flush=True)
    if not geometry['passed']:
        raise RuntimeError('模型干涉检查未通过')
    # 为四阶段实验明确启用验收模式，不改变默认演示路线。
    tree = ET.parse(root / 'worlds/heading_200m.sdf')
    tree.find('.//physics/real_time_update_rate').text = '1000'
    for name in ['heading_motion', 'total_station_sensor']:
        plugin = tree.find(f".//plugin[@name='{name}']")
        value = plugin.find('acceptance')
        if value is None:
            value = ET.SubElement(plugin, 'acceptance')
        value.text = 'true'
    tree.write(out / 'acceptance.sdf', encoding='unicode')
    env = os.environ.copy()
    env.update(ROS_DOMAIN_ID='160', GAZEBO_MASTER_URI='http://127.0.0.1:11360', GAZEBO_MODEL_DATABASE_URI='',
               GAZEBO_MODEL_PATH=str(root / 'scenarios/coal_face_v1/models'),
               GAZEBO_PLUGIN_PATH=str(root.parents[1] / 'install/coal_face_sim/lib') + ':' + env.get('GAZEBO_PLUGIN_PATH', ''))
    os.environ['ROS_DOMAIN_ID'] = '160'
    truth, observed, estimates = {}, {}, {}
    rclpy.init()
    node = rclpy.create_node('acceptance_evaluator')

    def on_truth(msg):
        """收集独立Gazebo光学中心真值；输入PointStamped；返回无。"""
        ns = msg.header.stamp.sec * 1000000000 + msg.header.stamp.nanosec
        truth[ns] = {'frame_id': msg.header.frame_id, 'position': [msg.point.x, msg.point.y, msg.point.z]}

    def on_observation(msg):
        """仅保存传感器角距；输入String；返回无。"""
        data = json.loads(msg.data)
        observed[data['stamp_ns']] = data

    def on_estimate(msg):
        """保存解算结果；输入String；返回无。"""
        data = json.loads(msg.data)
        estimates[data['stamp_ns']] = data

    node.create_subscription(PointStamped, '/prism/truth', on_truth, 1000)
    node.create_subscription(String, '/total_station/observation', on_observation, 1000)
    node.create_subscription(String, '/total_station/estimate', on_estimate, 1000)
    processes = []
    with (out / 'runtime.log').open('w') as log:
        observer = subprocess.Popen(['python3', str(root/'scripts/dust_observer.py')], env=env, stdout=log, stderr=log, start_new_session=True)
        processes.append(observer)
        solver = subprocess.Popen(['python3', str(root / 'scripts/station_solver.py')], env=env,
                                  stdout=log, stderr=log, start_new_session=True)
        processes.append(solver)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=.1)
                if any(i.node_name == 'station_solver' for i in node.get_subscriptions_info_by_topic('/total_station/observation')):
                    break
            server = subprocess.Popen(['gzserver', str(out / 'acceptance.sdf'), '-s', 'libgazebo_ros_init.so'],
                                      env=env, stdout=log, stderr=log, start_new_session=True)
            processes.append(server)
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=.02)
                if estimates and max(estimates) >= 101000000000 and truth and max(truth) >= 101000000000:
                    break
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError('仿真或解算进程提前退出')
            # 保存实际ROS图证据，参数事件订阅不算真值数据访问。
            graph = {topic: [i.node_name for i in node.get_subscriptions_info_by_topic(topic)]
                     for topic in ['/prism/truth', '/ground_truth', '/total_station/observation']}
        finally:
            for p in reversed(processes):
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGINT)
                    try:
                        p.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(p.pid, signal.SIGTERM)
                        p.wait(timeout=10)
            node.destroy_node()
            rclpy.shutdown()
    # 原始消息分别保存，三者只按完全相同的整数时间戳配对。
    for filename, records in [('truth', truth), ('observations', observed), ('estimates', estimates)]:
        with (out / f'{filename}.jsonl').open('w') as f:
            for ns, value in sorted(records.items()):
                f.write(json.dumps({'stamp_ns': ns, **value}, ensure_ascii=False) + '\n')
    keys = set(range(1000000000, 100000000000, 100000000))
    matched = keys & truth.keys() & observed.keys() & estimates.keys()
    unmatched = sorted(keys - matched)
    errors = {'static_zero': [], 'moving_zero': [], 'moving_noise': [], 'occlusion_valid': []}
    invalid = []
    rows = []
    identity_ok = True
    for ns in sorted(matched):
        tr, obs, est = truth[ns], observed[ns], estimates[ns]
        identity_ok &= (tr['frame_id'] == est['frame_id'] == 'world' and obs['frame_id'] == 'station'
                        and est['target_id'] == obs['target_id'] == 'prism_optical_center'
                        and obs['units'] == 'm,rad' and est['units'] == 'm')
        sec = ns / 1e9
        expected_valid = not (91 <= sec < 96)
        if not est['valid']:
            invalid.append({'stamp_ns': ns, 'position_is_null': est['position'] is None, 'reason': est['reason'], 'expected': not expected_valid})
            rows.append([ns, False, '', '', '', obs['reason']])
            continue
        error = np.array(est['position']) - np.array(tr['position'])
        label = 'static_zero' if sec < 8 else 'moving_zero' if sec < 28 else 'moving_noise' if sec < 88 else 'occlusion_valid'
        errors[label].append(error)
        rows.append([ns, True, *error, obs['reason']])
    metrics = {name: stats(values) for name, values in errors.items() if values}
    noise_keys = [ns for ns in matched if 28000000000 <= ns < 88000000000 and estimates[ns]['valid']]
    sigma2 = []
    for ns in noise_keys:
        d = np.linalg.norm(np.array(truth[ns]['position']) - [-1.9, 5, 2.1])
        sigma2.append((.001 + 1.5e-6 * d) ** 2 + 2 * (d * math.radians(2 / 3600)) ** 2)
    predicted = math.sqrt(float(np.mean(sigma2))) * 1000 if sigma2 else None
    noise_ratio = metrics['moving_noise']['rmse_3d_mm'] / predicted if predicted else None
    valid_matches = all(observed[ns]['valid'] == estimates[ns]['valid'] == (not 91000000000 <= ns < 96000000000) for ns in matched)
    graph_ok = 'station_solver' not in graph['/prism/truth'] + graph['/ground_truth'] and 'station_solver' in graph['/total_station/observation']
    checks = {'geometry': geometry['passed'], 'all_timestamps_exact': len(unmatched) == 0,
              'identity_frames_units': bool(identity_ok), 'solver_truth_isolation': graph_ok,
              'static_zero_below_1um': metrics.get('static_zero', {}).get('max_3d_mm', 1) < .001,
              'moving_zero_below_1um': metrics.get('moving_zero', {}).get('max_3d_mm', 1) < .001,
              'noise_rmse_ratio_0p7_to_1p3': noise_ratio is not None and .7 < noise_ratio < 1.3,
              'occlusion_validity_exact': valid_matches and len(invalid) == 50,
              'invalid_no_stale_position': all(r['position_is_null'] for r in invalid)}
    with (out / 'errors.csv').open('w') as f:
        writer = csv.writer(f)
        writer.writerow(['stamp_ns', 'valid', 'error_x_m', 'error_y_m', 'error_z_m', 'reason'])
        writer.writerows(rows)
    report = {'passed': all(checks.values()), 'checks': checks, 'metrics': metrics,
              'expected_samples': len(keys), 'matched_samples': len(matched), 'unmatched': unmatched,
              'invalid_samples': len(invalid), 'noise_predicted_rmse_3d_mm': predicted,
              'noise_rmse_ratio': noise_ratio, 'subscription_graph': graph,
              'tolerance': '无噪声三维最大误差<1微米；10Hz整数时间戳完全一致；噪声RMSE/一阶理论值0.7..1.3',
              'limits': '10Hz是验证采样率，不代表TS16性能；固定姿态和已知外参；无动态跟踪环路和粉尘模型'}
    (out / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    if not report['passed']:
        raise RuntimeError('验收未全部通过，见summary.json')


if __name__ == '__main__':
    main()
