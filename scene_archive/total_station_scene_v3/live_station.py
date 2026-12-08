"""独立ROS节点：真值→角距观测→定位估计，解算节点不订阅真值。"""
import json
from pathlib import Path
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.executors import SingleThreadedExecutor, ExternalShutdownException
from rclpy.qos import qos_profile_sensor_data
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from measurement import generate_observation, solve_observation, calibration_from_config, rotation, cross_track


class StationSensor(Node):
    def __init__(self, cfg):
        """初始化模拟观测节点；输入配置；建立真值订阅和角距发布器。"""
        super().__init__('total_station_sensor')
        self.cfg = cfg
        self.next_s = 0.
        self.previous_s = -1.
        self.rng = np.random.default_rng(0)
        self.pub = self.create_publisher(String, '/total_station/observation', 20)
        self.sub = self.create_subscription(Odometry, '/total_station/body_truth', self.receive,
                                            qos_profile_sensor_data)

    def receive(self, message):
        """按仿真时间采样；输入真值里程计；输出含噪角距观测，不附带真值坐标。"""
        stamp = message.header.stamp.sec + message.header.stamp.nanosec / 1e9
        if stamp < self.previous_s:
            self.next_s = 0.
            self.rng = np.random.default_rng(0)
        self.previous_s = stamp
        if stamp + 1e-9 < self.next_s:
            return
        self.next_s = stamp + 1 / self.cfg['sample_hz']
        p = message.pose.pose.position
        prism = np.array([p.x, p.y, p.z]) + rotation(self.cfg['known_body_yaw_rad']) @ self.cfg['prism_offset_m']
        observation = generate_observation(prism, stamp, self.cfg, self.rng)
        self.pub.publish(String(data=json.dumps(observation)))


class PositionEstimator(Node):
    def __init__(self, cfg):
        """初始化独立解算节点；输入标定配置；仅订阅角距消息，发布位置与偏距。"""
        super().__init__('total_station_estimator')
        self.cfg = cfg
        self.calibration = calibration_from_config(cfg)
        self.pub = self.create_publisher(String, '/total_station/estimate', 20)
        self.sub = self.create_subscription(String, '/total_station/observation', self.receive, 20)

    def receive(self, message):
        """解算角距消息；输入JSON观测；发布二维位置与有符号横向偏距，无返回值。"""
        observation = json.loads(message.data)
        result = solve_observation(observation, self.calibration)
        record = {'sample_s': observation['sample_s'], 'valid': result is not None,
                  'body_x_m': None, 'body_y_m': None, 'cross_track_m': None}
        if result is not None:
            record.update(body_x_m=float(result['body'][0]), body_y_m=float(result['body'][1]),
                          cross_track_m=cross_track(result['body'][:2], self.cfg))
        self.pub.publish(String(data=json.dumps(record)))


if __name__ == '__main__':
    # 实时节点当前限定零通信延迟，非零延迟在回放实验中评估。
    cfg = json.loads(Path(__file__).with_name('config.json').read_text())
    if cfg['latency_s'] != 0:
        raise ValueError('实时节点只支持零延迟；非零延迟使用experiment.py评估')
    rclpy.init()
    nodes = [StationSensor(cfg), PositionEstimator(cfg)]
    executor = SingleThreadedExecutor()
    for node in nodes:
        executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        executor.shutdown()
        for node in nodes:
            node.destroy_node()
        rclpy.try_shutdown()
