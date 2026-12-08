"""记录Gazebo原生时间戳真值并验证实际运动，不参与定位解算。"""
import argparse
import csv
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import numpy as np
import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from rclpy.qos import qos_profile_sensor_data

ROOT = Path(__file__).resolve().parent


class Recorder(Node):
    def __init__(self):
        """建立真值订阅；无输入；保存收到的原生坐标与时间。"""
        super().__init__('total_station_truth_recorder')
        self.rows = []
        self.estimates = []
        self.subscription = self.create_subscription(Odometry, '/total_station/body_truth',
                                                      self.receive, qos_profile_sensor_data)
        self.estimate_sub = self.create_subscription(String, '/total_station/estimate', self.receive_estimate, 20)

    def receive_estimate(self, message):
        """保存实时解算结果；输入JSON位置消息；返回无。"""
        self.estimates.append(json.loads(message.data))

    def receive(self, message):
        """接收P3D真值；输入Odometry；保存记录，无返回值。"""
        stamp = message.header.stamp.sec + message.header.stamp.nanosec / 1e9
        p = message.pose.pose.position
        self.rows.append([stamp, p.x, p.y, p.z])


def capture(output, gui):
    """独立启动和关闭本次仿真；输入输出目录、GUI开关；返回验收报告。"""
    output.mkdir(parents=True, exist_ok=False)
    # 使用独立端口及ROS域；只终止本脚本创建的进程组。
    env = dict(os.environ, ROS_DOMAIN_ID='156', GAZEBO_MASTER_URI='http://127.0.0.1:11356',
               GAZEBO_MODEL_DATABASE_URI='', GAZEBO_MODEL_PATH=str(ROOT / 'models'),
               GAZEBO_PLUGIN_PATH=str(ROOT / 'build_native') + os.pathsep + os.environ.get('GAZEBO_PLUGIN_PATH', ''))
    os.environ['ROS_DOMAIN_ID'] = '156'
    rclpy.init()
    node = Recorder()
    children = []
    try:
        with (output / 'gazebo.log').open('w') as log:
            live = subprocess.Popen(['python3', str(ROOT / 'live_station.py')], env=env,
                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            children.append(live)
            server = subprocess.Popen(['gzserver', '--verbose', '-s', 'libgazebo_ros_init.so',
                                       str(ROOT / 'world.sdf')], env=env, stdout=log,
                                      stderr=subprocess.STDOUT, start_new_session=True)
            children.append(server)
            if gui:
                children.append(subprocess.Popen(['gzclient'], env=env, stdout=log,
                                                  stderr=subprocess.STDOUT, start_new_session=True))
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline and (not node.rows or node.rows[-1][0] < 60):
                rclpy.spin_once(node, timeout_sec=.1)
                if server.poll() is not None:
                    raise RuntimeError('Gazebo提前退出，请检查gazebo.log')
            if not node.rows or node.rows[-1][0] < 60:
                raise RuntimeError('未获得完整60秒Gazebo真值')
    finally:
        # 正常完成和异常时均清理本次子进程，不影响用户其他仿真。
        for child in reversed(children):
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
        node.destroy_node()
        rclpy.shutdown()
    with (output / 'gazebo_truth.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['time_s', 'x', 'y', 'z'])
        writer.writerows(node.rows)
    data = np.asarray(node.rows)
    (output / 'live_estimates.json').write_text(json.dumps(node.estimates, indent=2))
    expected_y = 20 + .1 * np.clip(data[:, 0] - 5, 0, 50)
    residual = np.abs(data[:, 2] - expected_y)
    dt = np.diff(data[:, 0])
    report = {'source': 'Gazebo_P3D_native_timestamp', 'rows': len(data),
              'start_s': float(data[0, 0]), 'end_s': float(data[-1, 0]),
              'max_time_gap_s': float(np.max(dt)), 'final_y_m': float(data[-1, 2]),
              'max_route_residual_m': float(np.max(residual)),
              'live_estimate_count': len(node.estimates),
              'passed': bool(data[0, 0] < 5 and np.all(dt > 0) and np.max(dt) < .1
                             and np.max(residual) < .001 and abs(data[-1, 2] - 25) < .001
                             and len(node.estimates) >= 110)}
    (output / 'capture_validation.json').write_text(json.dumps(report, indent=2))
    if not report['passed']:
        raise AssertionError(report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--gui', action='store_true')
    args = parser.parse_args()
    print(json.dumps(capture(args.output, args.gui), indent=2))
