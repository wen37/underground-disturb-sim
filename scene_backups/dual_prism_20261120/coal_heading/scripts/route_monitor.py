#!/usr/bin/env python3
"""仅用全站仪估计监测直线路线偏差，不订阅真值。"""
import argparse
import json
import math
from pathlib import Path
import time
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from visualization_msgs.msg import Marker, MarkerArray
from geometry_msgs.msg import Point


def assess(estimate, config):
    """计算固定姿态下的路线偏差；输入估计和路线配置；返回状态字典。"""
    result = {'stamp_ns': estimate['stamp_ns'], 'frame_id': 'world', 'units': 'm',
              'valid': False, 'status': 'UNKNOWN', 'reason': estimate['reason'],
              'body_position': None, 'cross_track_m': None, 'along_track_m': None, 'within_segment': None,
              'limit_m': config['limit_m'], 'assumption': 'fixed_known_body_yaw'}
    if not estimate['valid']:
        return result
    if estimate['frame_id'] != 'world' or estimate.get('target_id') != 'prism_optical_center':
        result['reason'] = 'FRAME_OR_TARGET_MISMATCH'
        return result
    # 使用已知安装杆臂和固定航向换算机身参考点，航向不从单棱镜推断。
    ox, oy, oz = config['prism_offset_m']
    yaw = config['body_yaw_rad']
    offset = [math.cos(yaw)*ox-math.sin(yaw)*oy, math.sin(yaw)*ox+math.cos(yaw)*oy, oz]
    body = [p-o for p, o in zip(estimate['position'], offset)]
    a, b = config['start_xy_m'], config['end_xy_m']
    dx, dy = b[0]-a[0], b[1]-a[1]
    length = math.hypot(dx, dy)
    rx, ry = body[0]-a[0], body[1]-a[1]
    along = (rx*dx+ry*dy)/length
    cross = (rx*dy-ry*dx)/length
    status = 'OFF_ROUTE_RIGHT' if cross > config['limit_m'] else 'OFF_ROUTE_LEFT' if cross < -config['limit_m'] else 'ON_ROUTE'
    result.update(valid=True, status=status, reason='', body_position=body,
                  cross_track_m=cross, along_track_m=along, within_segment=0 <= along <= length)
    return result


class RouteMonitor(Node):
    """路线判断节点，只使用测量估计和设计配置。"""
    def __init__(self, config, output):
        """初始化路线、发布器和日志；输入配置与可选日志路径；返回节点。"""
        super().__init__('route_monitor')
        self.config = config
        if math.dist(config['start_xy_m'], config['end_xy_m']) <= 0 or config['limit_m'] <= 0:
            raise ValueError('路线长度和阈值必须大于零')
        self.log = output.open('w', buffering=1) if output else None
        self.publisher = self.create_publisher(String, '/heading/route_status', 100)
        self.markers = self.create_publisher(MarkerArray, '/heading/markers', 10)
        self.last_receive, self.stale = time.monotonic(), True
        self.latest = None
        self.create_subscription(String, '/total_station/estimate', self.receive, 1000)
        self.create_timer(.2, self.check_timeout)

    def receive(self, message):
        """处理全站仪估计；输入JSON消息；返回无。"""
        self.latest = assess(json.loads(message.data), self.config)
        self.last_receive, self.stale = time.monotonic(), False
        self.publish(self.latest)

    def check_timeout(self):
        """数据停止后清除当前有效判断；无入参；返回无。"""
        if not self.stale and time.monotonic()-self.last_receive > self.config['timeout_s']:
            self.stale = True
            data = dict(self.latest)
            data.update(valid=False, status='UNKNOWN', reason='DATA_TIMEOUT',
                        body_position=None, cross_track_m=None, along_track_m=None, within_segment=None)
            self.publish(data)

    def publish(self, data):
        """发布判断、日志与RViz标记；输入同时间戳状态；返回无。"""
        encoded = json.dumps(data, allow_nan=False)
        self.publisher.publish(String(data=encoded))
        if self.log:
            self.log.write(encoded+'\n')
        # 设计线和容差边界是参考，不替代真实运动轨迹。
        markers = []
        a, b = self.config['start_xy_m'], self.config['end_xy_m']
        length = math.dist(a, b)
        nx, ny = (b[1]-a[1])/length, -(b[0]-a[0])/length
        for index, offset in enumerate([0, -self.config['limit_m'], self.config['limit_m']]):
            marker = Marker()
            marker.header.frame_id = 'world'
            marker.ns, marker.id, marker.type = 'route_monitor', index, Marker.LINE_STRIP
            marker.pose.orientation.w = 1.0
            marker.scale.x = .015
            marker.color.r, marker.color.g, marker.color.b, marker.color.a = (0.2, .8, 1.0, 1.0) if index == 0 else (1.0, .7, .2, .8)
            marker.points = [Point(x=p[0]+offset*nx, y=p[1]+offset*ny, z=.05) for p in [a, b]]
            markers.append(marker)
        label = Marker()
        label.header.frame_id = 'world'
        label.ns, label.id, label.type = 'route_monitor', 10, Marker.TEXT_VIEW_FACING
        label.pose.orientation.w = 1.0
        label.pose.position.x, label.pose.position.y, label.pose.position.z = 0.0, 25.0, 4.0
        label.scale.z = .45
        label.color.r, label.color.g, label.color.b, label.color.a = 1.0, 1.0, 1.0, 1.0
        deviation = f"{data['cross_track_m']*1000:+.1f} mm" if data['valid'] else 'UNKNOWN'
        label.text = f"ROUTE: {data['status']} | {deviation}\nLimit +/-{self.config['limit_m']*1000:.0f} mm (TEST ONLY)\nFixed heading assumption | {data['stamp_ns']/1e9:.1f} s"
        markers.append(label)
        self.markers.publish(MarkerArray(markers=markers))


def main():
    """启动监测节点；输入配置和可选输出文件；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args, ros = parser.parse_known_args()
    rclpy.init(args=ros)
    node = RouteMonitor(json.loads(args.config.read_text()), args.output)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node.log:
            node.log.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
