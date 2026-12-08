#!/usr/bin/env python3
"""同步机身估计驱动的直巷纠偏控制器。"""
import argparse
import json
import math

import rclpy
from geometry_msgs.msg import TwistStamped
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import String


class Controller(Node):
    def __init__(self, mode):
        """输入运行模式，初始化定位订阅和指令发布；返回节点实例。"""
        super().__init__("route_correction", parameter_overrides=[
            Parameter("use_sim_time", value=True)])
        self.mode = mode
        self.last_ns = -1
        self.command = self.create_publisher(TwistStamped, "/correction/command", 100)
        self.audit = self.create_publisher(String, "/correction/decision", 100)
        self.create_subscription(String, "/body/estimate", self.receive, 100)

    def receive(self, msg):
        """输入同戳机身估计，校验时效并发布控制决策；无返回值。"""
        data = json.loads(msg.data)
        ns = int(data["stamp_ns"])
        now = self.get_clock().now().nanoseconds
        reason = ""
        if not data["valid"]:
            reason = data["reason"]
        elif ns <= self.last_ns:
            reason = "重复或乱序"
        elif now - ns > 300_000_000:
            reason = "过期"
        decision = dict(stamp_ns=ns, issued_ns=now, reason=reason, mode=self.mode)
        if not reason:
            self.last_ns = ns
            # 模型前向轴为局部+Y，解算器相对该轴输出航向。
            desired = math.atan2(data["position"][0], 2.0)
            angle = desired - data["yaw_rad"]
            error = math.atan2(math.sin(angle), math.cos(angle))
            limit = math.radians(3.0)
            omega = max(-limit, min(limit, 0.5 * error))
            moving = ns >= 5_000_000_000 and self.mode != "static"
            cmd = TwistStamped()
            cmd.header.stamp.sec, cmd.header.stamp.nanosec = divmod(ns, 1_000_000_000)
            cmd.header.frame_id = "base_link"
            cmd.twist.linear.x = 0.1 if moving else 0.0
            if moving and self.mode == "on":
                cmd.twist.angular.z = omega
            elif moving and self.mode == "sign":
                cmd.twist.angular.z = math.radians(1.0)
            self.command.publish(cmd)
            decision.update(desired_rad=desired, error_rad=error, v=cmd.twist.linear.x,
                            omega=cmd.twist.angular.z)
        self.audit.publish(String(data=json.dumps(decision)))


def main():
    """从命令行读取控制模式并处理定位事件；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["on", "off", "static", "sign"])
    args = parser.parse_args()
    rclpy.init()
    node = Controller(args.mode)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
