#!/usr/bin/env python3
"""双轴倾角仪：以仿真姿态生成观测；安装轴与机身轴平行。"""
import json
import math
import random

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import String


def tilt_from_quaternion(x, y, z, w):
    """由姿态求两轴倾角；输入四元数；返回俯仰、横滚弧度。"""
    norm = math.sqrt(x*x + y*y + z*z + w*w)
    if not math.isfinite(norm) or norm < 1e-12:
        raise ValueError('INVALID_QUATERNION')
    x, y, z, w = (v / norm for v in (x, y, z, w))
    # 世界竖直方向在机身坐标系中的分量，不依赖世界航向角。
    ux = 2 * (x*z - w*y)
    uy = 2 * (y*z + w*x)
    uz = 1 - 2 * (x*x + y*y)
    if uz <= 1e-9:
        raise ValueError('OUT_OF_UPRIGHT_RANGE')
    return math.atan2(uy, math.hypot(ux, uz)), math.atan2(-ux, uz)


class Inclinometer(Node):
    """生成理想或带固定偏差和高斯噪声的两轴观测。"""

    def __init__(self):
        """读取配置并建立接口；无入参；返回节点实例。"""
        super().__init__('gud90e_inclinometer')
        defaults = {'rate_hz': 10.0, 'noise_enabled': False,
                    'pitch_bias_deg': 0.0, 'roll_bias_deg': 0.0,
                    'pitch_sigma_deg': 0.02, 'roll_sigma_deg': 0.02,
                    'seed': 20261120}
        for key, value in defaults.items():
            self.declare_parameter(key, value)
        self.cfg = {key: self.get_parameter(key).value for key in defaults}
        for key in ('rate_hz', 'pitch_bias_deg', 'roll_bias_deg',
                    'pitch_sigma_deg', 'roll_sigma_deg'):
            if not math.isfinite(self.cfg[key]):
                raise ValueError('配置必须为有限数值：' + key)
        if self.cfg['rate_hz'] <= 0 or min(self.cfg['pitch_sigma_deg'], self.cfg['roll_sigma_deg']) < 0:
            raise ValueError('采样率必须为正，标准差不能为负')
        self.period_ns = round(1e9 / self.cfg['rate_hz'])
        if self.period_ns < 1:
            raise ValueError('采样率过高')
        self.last_ns = None
        self.rng = random.Random(self.cfg['seed'])
        self.publisher = self.create_publisher(String, '/inclinometer/observation', 100)
        self.create_subscription(Odometry, '/ground_truth', self.receive, 100)

    def receive(self, msg):
        """按仿真时间采样并加误差；输入机身真值；返回无。"""
        stamp = msg.header.stamp
        ns = stamp.sec * 1000000000 + stamp.nanosec
        if self.last_ns is not None and ns < self.last_ns:
            self.last_ns = None
            self.rng.seed(self.cfg['seed'])
        if self.last_ns is not None and ns // self.period_ns == self.last_ns // self.period_ns:
            return
        self.last_ns = ns
        enabled = self.cfg['noise_enabled']
        result = {'stamp_ns': ns, 'frame_id': 'gud90e_link', 'body_frame_id': 'base_link',
                  'units': 'rad', 'valid': True, 'reason': '', 'noise': enabled,
                  'pitch_rad': None, 'roll_rad': None,
                  'pitch_variance_rad2': math.radians(self.cfg['pitch_sigma_deg'])**2 if enabled else 0.0,
                  'roll_variance_rad2': math.radians(self.cfg['roll_sigma_deg'])**2 if enabled else 0.0}
        try:
            q = msg.pose.pose.orientation
            pitch, roll = tilt_from_quaternion(q.x, q.y, q.z, q.w)
            # 固定安装旋转为单位旋转；误差只作用于观测，不修改Gazebo真值。
            if enabled:
                pitch += math.radians(self.cfg['pitch_bias_deg'] + self.rng.gauss(0, self.cfg['pitch_sigma_deg']))
                roll += math.radians(self.cfg['roll_bias_deg'] + self.rng.gauss(0, self.cfg['roll_sigma_deg']))
            result.update(pitch_rad=pitch, roll_rad=roll)
        except ValueError as error:
            result.update(valid=False, reason=str(error))
        self.publisher.publish(String(data=json.dumps(result, allow_nan=False)))


def main():
    """启动倾角仪节点；输入ROS命令行参数；返回无。"""
    rclpy.init()
    node = Inclinometer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
