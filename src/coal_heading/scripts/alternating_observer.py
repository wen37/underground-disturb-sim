#!/usr/bin/env python3
"""依据整数采样时间选择理想角距，保留原始时间戳。"""
import argparse
import json
from pathlib import Path
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class AlternatingObserver(Node):
    """实验专用双目标交替采样器。"""

    def __init__(self, cfg):
        """建立独立输入与观测输出；输入配置；返回节点。"""
        super().__init__('alternating_observer')
        self.start = int(cfg['start_ns'])
        self.interval = int(cfg['interval_ns'])
        self.end = int(cfg['end_ns'])
        assert self.start >= 0 and self.interval > 0 and self.end >= self.start
        self.seen = set()
        self.latest = [-1, -1]
        self.diagnostic = self.create_publisher(String, '/experiment/async_diagnostic', 1000)
        self.outputs = []
        for i, topic in enumerate(['/total_station/raw_observation', '/total_station/prism2/raw_observation']):
            self.outputs.append(self.create_publisher(String, topic, 1000))
            self.create_subscription(String, f'/experiment/ideal/p{i}', lambda msg, kind=i: self.receive(msg, kind), 1000)

    def receive(self, msg, kind):
        """只发布目标时刻的当前目标；输入消息和目标序号；返回无。"""
        obs = json.loads(msg.data)
        stamp = int(obs['stamp_ns'])
        # 每路输入独立检查缺帧，避免不同话题的回调先后影响调度。
        for k, expected in enumerate(range(self.start, self.end + 1, self.interval)):
            if k % 2 == kind and self.latest[kind] < expected < stamp and k not in self.seen:
                self.diagnostic.publish(String(data=json.dumps({'event': 'missed', 'sequence_id': k, 'stamp_ns': stamp, 'expected_ns': expected})))
        self.latest[kind] = max(self.latest[kind], stamp)
        delta = stamp - self.start
        if delta < 0 or stamp > self.end or delta % self.interval:
            return
        k = delta // self.interval
        if k % 2 != kind:
            return
        if k in self.seen:
            self.diagnostic.publish(String(data=json.dumps({'event': 'duplicate', 'sequence_id': k, 'stamp_ns': stamp})))
            return
        self.seen.add(k)
        self.outputs[kind].publish(msg)
        self.diagnostic.publish(String(data=json.dumps({'event': 'sample', 'sequence_id': k, 'target_index': kind + 1, 'stamp_ns': stamp})))


def main():
    """读取配置并执行采样；输入命令行；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, required=True)
    args, ros = parser.parse_known_args()
    rclpy.init(args=ros)
    node = AlternatingObserver(json.loads(args.config.read_text()))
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
