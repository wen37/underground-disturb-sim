#!/usr/bin/env python3
"""仅订阅角距观测的定位节点；不读取Gazebo或真值话题。"""
import json
import math
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


def solve(data, station, yaw):
    """以角距和标定恢复光学中心；输入观测和外参；返回估计字典。"""
    result = {'stamp_ns': data['stamp_ns'], 'frame_id': 'world', 'units': 'm',
              'target_id': data['target_id'], 'valid': data['valid'], 'reason': data['reason'], 'position': None}
    if data['valid']:
        d = data['range_m']
        az = data['azimuth_rad'] + yaw
        el = data['elevation_rad']
        result['position'] = [station[0] + d * math.cos(el) * math.cos(az),
                              station[1] + d * math.cos(el) * math.sin(az),
                              station[2] + d * math.sin(el)]
    return result


class StationSolver(Node):
    """独立角距解算器，只接收观测和固定标定参数。"""

    def __init__(self):
        """初始化接口与外参；无入参；返回节点实例。"""
        super().__init__('station_solver')
        self.declare_parameter('station', [-1.9, 5.0, 2.1])
        self.declare_parameter('station_yaw', 0.35)
        self.station = self.get_parameter('station').value
        self.yaw = self.get_parameter('station_yaw').value
        self.publisher = self.create_publisher(String, '/total_station/estimate', 1000)
        self.create_subscription(String, '/total_station/observation', self.receive, 1000)

    def receive(self, msg):
        """接收角距并保留原采样时间；输入String；返回无。"""
        result = solve(json.loads(msg.data), self.station, self.yaw)
        self.publisher.publish(String(data=json.dumps(result, allow_nan=False)))


def main():
    """运行独立解算进程；无入参；返回无。"""
    rclpy.init()
    node = StationSolver()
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
