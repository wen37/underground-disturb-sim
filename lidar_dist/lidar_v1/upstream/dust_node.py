#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ROS 2 (Humble) 节点：煤尘测距误差注入（薄封装，核心逻辑在 dust_error.py）。

数据流：
  /scan_ideal (LaserScan) ──┐
  dust_concentration (Float32, mg/m³) ──┤→ 注入(丢点+相位漂移) →
      ├─ /scan_dust       (LaserScan,   NaN=被粉尘吞掉)
      ├─ /dust_drop_mask  (ByteMultiArray, 1=丢点)
      └─ /dust_correction (Float32MultiArray, 每束模型预测偏差, m)

运行：ros2 run 或 python3 dust_node.py（需先 source ROS 环境）
参数见 dust_config.yaml
"""
import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from std_msgs.msg import ByteMultiArray, Float32, Float32MultiArray

from dust_error import DustErrorModel


class DustErrorNode(Node):
    def __init__(self):
        super().__init__('dust_error_node')
        self.declare_parameter('params_file', '')      # dust_params.json 路径（默认同目录）
        self.declare_parameter('bin_label', '')        # 粒径档相位参数（空=全局）
        self.declare_parameter('concentration', 0.0)   # 未收到尘场消息时的静态回退浓度
        self.declare_parameter('seed', 0)              # 随机种子（0=系统熵）
        pf = self.get_parameter('params_file').value or None
        bl = self.get_parameter('bin_label').value or None
        seed = int(self.get_parameter('seed').value)
        self.model = DustErrorModel(params_path=pf, bin_label=bl,
                                    seed=seed if seed > 0 else None)
        self.c_static = float(self.get_parameter('concentration').value)
        self.c_latest = None
        self.sub_scan = self.create_subscription(LaserScan, 'scan_ideal', self.on_scan, 10)
        self.sub_c = self.create_subscription(Float32, 'dust_concentration', self.on_c, 10)
        self.pub_scan = self.create_publisher(LaserScan, 'scan_dust', 10)
        self.pub_corr = self.create_publisher(Float32MultiArray, 'dust_correction', 10)
        self.pub_mask = self.create_publisher(ByteMultiArray, 'dust_drop_mask', 10)
        self.get_logger().info(
            f'dust_error_node 就绪: κ={self.model.kappa:.3e}, cap={self.model.cap} mg/m³, '
            f'bin={self.bin_disp}, 静态浓度回退={self.c_static}')

    @property
    def bin_disp(self):
        return self.model.bin_label or 'global'

    def on_c(self, msg):
        self.c_latest = float(msg.data)

    def on_scan(self, msg):
        c = self.c_latest if self.c_latest is not None else self.c_static
        res = self.model.inject_scan(np.array(msg.ranges, dtype=np.float32), c)
        out = LaserScan()
        out.header = msg.header
        out.angle_min = msg.angle_min
        out.angle_max = msg.angle_max
        out.angle_increment = msg.angle_increment
        out.time_increment = msg.time_increment
        out.scan_time = msg.scan_time
        out.range_min = msg.range_min
        out.range_max = msg.range_max
        out.ranges = [float(x) for x in res['ranges']]   # 丢点处已是 NaN
        self.pub_scan.publish(out)
        m = ByteMultiArray()
        m.data = [int(d) for d in res['drop_mask']]
        self.pub_mask.publish(m)
        cmsg = Float32MultiArray()
        cmsg.data = [float(x) for x in res['correction']]
        self.pub_corr.publish(cmsg)
        if res['capped']:
            self.get_logger().warning(
                f'浓度 {c:.0f} 超过标定上限 {self.model.cap}，已截断', throttle_duration_sec=5.0)


def main(args=None):
    rclpy.init(args=args)
    node = DustErrorNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
