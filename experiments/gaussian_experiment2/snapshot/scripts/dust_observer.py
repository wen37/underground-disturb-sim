#!/usr/bin/env python3
"""唯一公开角距发布节点；从安装目录加载独立粉尘算法。"""
import argparse
import json
from pathlib import Path
import sys
from ament_index_python.packages import get_package_share_directory
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class Observer(Node):
    """原始角距到公开角距的无状态适配节点。"""
    def __init__(self, adapter):
        """初始化订阅与发布；输入算法实例；返回节点。"""
        super().__init__('dust_observer')
        self.adapter = adapter
        self.output = self.create_publisher(String, '/total_station/observation', 1000)
        self.diagnostic = self.create_publisher(String, '/dust/diagnostic', 1000)
        self.create_subscription(String, '/total_station/raw_observation', self.receive, 1000)

    def receive(self, msg):
        """保留采样时刻合成观测；输入原始JSON；返回无。"""
        observation, diagnostic = self.adapter.measure(json.loads(msg.data))
        self.output.publish(String(data=json.dumps(observation, allow_nan=False)))
        self.diagnostic.publish(String(data=json.dumps(diagnostic, allow_nan=False)))


def main():
    """启动安装后的适配模块；输入配置和可选模块目录；返回无。"""
    share = Path(get_package_share_directory('coal_face_sim'))
    parser = argparse.ArgumentParser()
    parser.add_argument('--module-dir', type=Path, default=share/'dust/lidar_v2')
    parser.add_argument('--config', type=Path, default=share/'dust/lidar_v2/model_config.json')
    args, ros = parser.parse_known_args()
    sys.path.insert(0, str(args.module_dir))
    from dust_model import DustAdapter, load_config
    rclpy.init(args=ros)
    node = Observer(DustAdapter(load_config(args.config)))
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
