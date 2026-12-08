"""运行Gazebo几何实验，并独立生成角距观测和定位误差报告。"""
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
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data


def solve(observed, station):
    """仅以角距和标定解算；输入N×3角距及测站位置；返回N×3坐标。"""
    d, a, e = observed.T
    return np.column_stack([d * np.cos(e) * np.cos(a), d * np.cos(e) * np.sin(a), d * np.sin(e)]) + station


def observe(points, cfg, rng, mount=None):
    """合成角距；输入目标坐标、配置、随机源及固定安装误差；返回角距数组。"""
    v = points + (np.zeros(3) if mount is None else mount) - np.array(cfg['station_xyz_m'])
    d = np.linalg.norm(v, axis=1)
    a = np.arctan2(v[:, 1], v[:, 0])
    e = np.arctan2(v[:, 2], np.linalg.norm(v[:, :2], axis=1))
    angular = math.radians(cfg['angle_sigma_arcsec'] / 3600)
    return np.column_stack([d + rng.normal(size=len(d)) * (cfg['range_sigma_m'] + d * cfg['range_ppm'] * 1e-6),
                            a + rng.normal(0, angular, len(d)), e + rng.normal(0, angular, len(d))])


def metrics(errors):
    """汇总平面定位误差；输入N×3误差；返回毫米统计。"""
    planar = np.linalg.norm(errors[:, :2], axis=1) * 1000
    return {'n': len(errors), 'xy_rmse_mm': float(np.sqrt(np.mean(planar ** 2))),
            'xy_p95_mm': float(np.percentile(planar, 95)), 'xy_max_mm': float(np.max(planar)),
            'cross_rmse_mm': float(np.sqrt(np.mean(errors[:, 0] ** 2)) * 1000)}


def check_geometry(root):
    """用已有网格解析器核查保守设备包络；输入包目录；返回采样净空。"""
    tools = root / 'scenarios/coal_face_v1/tools'
    sys.path.insert(0, str(tools))
    from measure_clearance import collision_triangles, Rays
    models = root / 'scenarios/coal_face_v1/models'
    ray = Rays(collision_triangles(models / 'subt_tunnel_tile_5', models))
    # 设备外廓横向最大1.6米，再计入0.1米偏移；顶高2.431米。
    origins, directions = [], []
    for y in np.linspace(-9.99, 9.99, 101):
        for x in [-1.7, 0, 1.7]:
            origins.append([x, y, .1])
            directions.append([0, 0, 1])
    roof = ray.cast(origins, directions) + .1 - 2.431
    # 净宽沿高度与纵向采样，避免仅查中心线高度。
    origins, directions = [], []
    for y in np.linspace(-9.99, 9.99, 41):
        for z in np.linspace(.1, 2.431, 10):
            for sign in [-1, 1]:
                origins.append([0, y, z])
                directions.append([sign, 0, 0])
    sides = ray.cast(origins, directions) - 1.7
    return {'roof_min_m': float(np.min(roof)), 'side_min_m': float(np.min(sides)),
            'rays': len(roof) + len(sides), 'passed': bool(np.min(roof) > 0 and np.min(sides) > 0),
            'scope': '重复直段包络采样；非连续空间全局碰撞证明，不含履带地面接触动力学'}


def run_gazebo(root, out):
    """启动隔离仿真并采集P3D；输入源码与输出目录；返回真值记录。"""
    tree = ET.parse(root / 'worlds/heading_200m.sdf')
    w = tree.getroot().find('world')
    w.find('physics/real_time_update_rate').text = '0'
    plugin = w.find("model[@name='ebz200h']/plugin[@name='heading_motion']")
    plugin.find('experiment').text = 'true'
    ET.SubElement(plugin, 'output').text = str(out / 'geometry.csv')
    tree.write(out / 'experiment.sdf', encoding='unicode')
    env = os.environ.copy()
    env['GAZEBO_MODEL_PATH'] = str(root / 'scenarios/coal_face_v1/models')
    env['GAZEBO_MODEL_DATABASE_URI'] = ''
    env['GAZEBO_PLUGIN_PATH'] = str(root.parents[1] / 'install/coal_face_sim/lib') + ':' + env.get('GAZEBO_PLUGIN_PATH', '')
    env['GAZEBO_MASTER_URI'] = 'http://127.0.0.1:11358'
    env['ROS_DOMAIN_ID'] = '158'
    os.environ['ROS_DOMAIN_ID'] = '158'
    rows = []
    # 用独立P3D验证实际状态，不把轨迹参考直接当传感器真值。
    rclpy.init()
    node = rclpy.create_node('heading_experiment_capture')

    def capture(msg):
        """收集Gazebo P3D消息；输入Odometry；返回无。"""
        p = msg.pose.pose.position
        rows.append([msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9, p.x, p.y, p.z])

    node.create_subscription(Odometry, '/ground_truth', capture, qos_profile_sensor_data)
    with (out / 'gazebo.log').open('w') as log:
        proc = subprocess.Popen(['gzserver', str(out / 'experiment.sdf'), '-s', 'libgazebo_ros_init.so'],
                                env=env, stdout=log, stderr=log, start_new_session=True)
        try:
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline and (not rows or rows[-1][0] < 122):
                rclpy.spin_once(node, timeout_sec=.05)
                if proc.poll() is not None:
                    raise RuntimeError('Gazebo提前退出')
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGINT)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=10)
            node.destroy_node()
            rclpy.shutdown()
    if not rows or rows[-1][0] < 122:
        raise RuntimeError('未跑完122秒仿真，请检查日志')
    np.savetxt(out / 'p3d_truth.csv', rows, delimiter=',', header='t,x,y,z', comments='')
    return np.asarray(rows)


def main():
    """执行几何、动态和随机重复实验；输入命令行输出目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]
    cfg = json.loads((root / 'config/heading_reference.json').read_text())
    (out / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    clearance = check_geometry(root)
    print('净空:', clearance, flush=True)
    if not clearance['passed']:
        raise RuntimeError('设备包络净空检查失败')
    truth = run_gazebo(root, out)
    rows = list(csv.DictReader((out / 'geometry.csv').open()))
    station = np.array(cfg['station_xyz_m'])
    results = {'geometry': clearance, 'p3d_count': len(truth), 'static': [], 'dynamic': [], 'visibility': []}
    all_measurements = []
    # 静态重复实验：每个距离30次独立安装，每次100个合成观测。
    for case, nominal in enumerate([10, 20, 30, 50, 75, 100, 150]):
        own = [r for r in rows if int(r['case_id']) == case and int(r['visible'])]
        if not own:
            raise RuntimeError(f'距离{nominal}米无有效视线')
        p = np.array([float(own[-1][k]) for k in ['prism_x', 'prism_y', 'prism_z']])
        targets = np.tile(p, (100, 1))
        instrument_errors, mounted_errors = [], []
        for seed in range(30):
            rng = np.random.default_rng(17000 + seed)
            obs = observe(targets, cfg, rng)
            estimate = solve(obs, station)
            instrument_errors.extend(estimate - targets)
            mount = rng.normal(0, cfg['prism_mount_sigma_m'], 3)
            mounted_errors.extend(solve(observe(targets, cfg, rng, mount), station) - targets)
            for i in range(len(obs)):
                all_measurements.append([case, seed, i, *obs[i], *targets[i], *estimate[i]])
        results['static'].append({'nominal_longitudinal_m': nominal, 'slant_m': float(np.linalg.norm(p - station)),
                                  'instrument_only': metrics(np.array(instrument_errors)),
                                  'with_mount_assumption': metrics(np.array(mounted_errors))})
    # 动态实验只按4秒间隔取真实运动状态；理想瞬时模型不冒充设备跟踪性能。
    for case in [7, 8, 9]:
        own = [r for r in rows if int(r['case_id']) == case]
        chosen, last = [], -100
        for row in own:
            if float(row['t']) - last >= 3.999 and int(row['visible']):
                chosen.append(row)
                last = float(row['t'])
        if not chosen:
            raise RuntimeError('动态路径不可见')
        p = np.array([[float(r[k]) for k in ['prism_x', 'prism_y', 'prism_z']] for r in chosen])
        obs = observe(p, cfg, np.random.default_rng(case))
        est = solve(obs, station)
        result = metrics(est - p)
        result.update(case_id=case, actual_offset_m=float(p[0, 0]), estimated_mean_offset_m=float(est[:, 0].mean()),
                      travel_sampled_m=float(own[-1]['body_y']) - float(own[0]['body_y']))
        results['dynamic'].append(result)
        for i in range(len(obs)):
            all_measurements.append([case, case, i, *obs[i], *p[i], *est[i]])
    # 检查实体挡板进出导致的观测失效，避开切换边界。
    for label, begin, end, expected in [('before', 111, 112.9, True), ('blocked', 113.2, 117.8, False), ('after', 118.2, 121.8, True)]:
        subset = [r for r in rows if begin <= float(r['t']) <= end]
        good = sum(bool(int(r['visible'])) == expected for r in subset)
        results['visibility'].append({'phase': label, 'n': len(subset), 'correct': good,
                                      'hit_examples': sorted(set(r['hit'] for r in subset))})
    with (out / 'observations_estimates.csv').open('w') as f:
        writer = csv.writer(f)
        writer.writerow(['case', 'seed', 'sample', 'range', 'azimuth', 'elevation', 'truth_x', 'truth_y', 'truth_z', 'estimate_x', 'estimate_y', 'estimate_z'])
        writer.writerows(all_measurements)
    results['passed'] = all(v['n'] > 0 and v['n'] == v['correct'] for v in results['visibility'])
    results['limitations'] = ['静态每档3000次为合成观测，不是3000次实体设备试验', '动态为理想瞬时角距，未模拟TS16跟踪环路与曝光积分',
                               '静态测站外参已知；后视点仅示意；无移站阈值结论', '只定位棱镜，不解算完整机身姿态']
    (out / 'summary.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(json.dumps(results, ensure_ascii=False, indent=2), flush=True)
    if not results['passed']:
        raise RuntimeError('遮挡试验未通过')


if __name__ == '__main__':
    main()
