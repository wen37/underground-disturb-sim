#!/usr/bin/env python3
"""双棱镜与倾角仪联合定位，仅使用观测和固定安装标定。"""
import json
import math
import time
from pathlib import Path
import numpy as np
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from ament_index_python.packages import get_package_share_directory


def rotation(pitch, roll, yaw=0.0):
    """生成Rz Rx Ry旋转；输入弧度倾角及航向；返回3×3矩阵。"""
    cp, sp, cr, sr, cy, sy = math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll), math.cos(yaw), math.sin(yaw)
    return np.array([[cy,-sy,0],[sy,cy,0],[0,0,1]]) @ np.array([[1,0,0],[0,cp,-sp],[0,sp,cp]]) @ np.array([[cr,0,sr],[0,1,0],[-sr,0,cr]])


def solve(p1, p2, tilt, cfg):
    """联合解算机身位置；输入三路同刻观测及标定；返回结果字典。"""
    result = {'stamp_ns': p1['stamp_ns'], 'frame_id': 'world', 'reference_point': 'base_link',
              'units': 'm,rad', 'valid': False, 'reason': '', 'position': None,
              'pitch_rad': None, 'roll_rad': None, 'yaw_rad': None}
    try:
        if not p1['stamp_ns'] == p2['stamp_ns'] == tilt['stamp_ns']:
            raise ValueError('TIME_MISMATCH')
        for label, obs in [('PRISM1',p1),('PRISM2',p2),('INCLINOMETER',tilt)]:
            if not obs['valid']:
                raise ValueError(label + ':' + obs.get('reason','INVALID'))
        if p1['target_id'] != 'prism_optical_center' or p2['target_id'] != 'prism_front_optical_center':
            raise ValueError('TARGET_MISMATCH')
        if tilt['frame_id'] != 'gud90e_link' or tilt.get('body_frame_id') != 'base_link' or tilt['units'] != 'rad':
            raise ValueError('INCLINOMETER_FRAME_OR_UNITS')
        points = []
        # 先将测站系角距转换到世界系；不读取位置真值。
        for obs in (p1,p2):
            if obs['frame_id'] != 'station' or obs['units'] != 'm,rad':
                raise ValueError('STATION_FRAME_OR_UNITS')
            d, a, e = obs['range_m'], obs['azimuth_rad']+cfg['station_yaw_rad'], obs['elevation_rad']
            if not all(math.isfinite(v) for v in (d,a,e)) or d <= 0:
                raise ValueError('INVALID_ANGLE_RANGE')
            points.append(np.array(cfg['station_xyz_m']) + d*np.array([math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)]))
        pitch, roll = tilt['pitch_rad'], tilt['roll_rad']
        if not all(math.isfinite(v) and abs(v)<math.pi/2 for v in (pitch,roll)):
            raise ValueError('INVALID_TILT')
        rear, front = np.array(cfg['prism_offset_m']), np.array(cfg['prism_front_offset_m'])
        leveling = rotation(pitch,roll)
        baseline = points[1]-points[0]
        tilted_baseline = leveling @ (front-rear)
        if min(np.linalg.norm(baseline[:2]),np.linalg.norm(tilted_baseline[:2])) < 1e-6:
            raise ValueError('DEGENERATE_BASELINE')
        # 先补偿安装高差及两轴倾角，再由水平基线求航向。
        yaw = math.atan2(baseline[1],baseline[0])-math.atan2(tilted_baseline[1],tilted_baseline[0])
        yaw = math.atan2(math.sin(yaw),math.cos(yaw))
        matrix = rotation(pitch,roll,yaw)
        estimates = [points[0]-matrix@rear, points[1]-matrix@front]
        position = (estimates[0]+estimates[1])/2
        result.update(valid=True, position=position.tolist(), pitch_rad=pitch, roll_rad=roll, yaw_rad=yaw,
                      baseline_length_m=float(np.linalg.norm(baseline)),
                      baseline_length_error_m=float(np.linalg.norm(baseline)-np.linalg.norm(front-rear)),
                      reference_disagreement_m=float(np.linalg.norm(estimates[1]-estimates[0])))
    except (ValueError, KeyError, TypeError) as error:
        result['reason'] = str(error)
    return result


class BodyPositionSolver(Node):
    """按仿真时间戳配对三路观测，缺测时输出无效结果。"""

    def __init__(self):
        """加载固定标定并建立观测接口；无入参；返回节点实例。"""
        super().__init__('body_position_solver')
        default = str(Path(get_package_share_directory('coal_face_sim'))/'config/heading_reference.json')
        self.declare_parameter('reference_config', default)
        self.cfg = json.loads(Path(self.get_parameter('reference_config').value).read_text())
        self.pending, self.last = {}, {}
        self.output = self.create_publisher(String,'/body/estimate',100)
        topics = ['/total_station/observation','/total_station/prism2/observation','/inclinometer/observation']
        for index, topic in enumerate(topics):
            self.create_subscription(String,topic,lambda msg,i=index:self.receive(msg,i),100)
        self.create_timer(.1,self.expire)

    def receive(self, msg, index):
        """缓存并配对同刻观测；输入消息和来源编号；返回无。"""
        try:
            obs = json.loads(msg.data)
            ns = int(obs['stamp_ns'])
        except (ValueError,KeyError,TypeError):
            self.get_logger().warning('忽略无法解析的观测')
            return
        if index in self.last and ns < self.last[index]:
            self.pending.clear()
            self.last.clear()
        self.last[index] = ns
        entry = self.pending.setdefault(ns,{'arrival':time.monotonic(),'observations':{}})
        entry['observations'][index] = obs
        if len(entry['observations']) == 3:
            data = entry['observations']
            self.publish(solve(data[0],data[1],data[2],self.cfg))
            del self.pending[ns]
        self.expire()

    def publish(self, result):
        """发布JSON解算结果；输入结果字典；返回无。"""
        self.output.publish(String(data=json.dumps(result,allow_nan=False)))

    def expire(self):
        """清理未配齐观测，禁止使用旧倾角或旧棱镜；无入参；返回无。"""
        now = time.monotonic()
        for ns, entry in list(self.pending.items()):
            if now-entry['arrival'] > 1.0 or len(self.pending)>200:
                self.publish({'stamp_ns':ns,'frame_id':'world','reference_point':'base_link','units':'m,rad',
                              'valid':False,'reason':'MISSING_SYNCHRONIZED_OBSERVATION','position':None})
                del self.pending[ns]


def main():
    """运行独立联合定位节点；输入ROS参数；返回无。"""
    rclpy.init()
    node = BodyPositionSolver()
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
