#!/usr/bin/env python3
"""严格时间配对的RViz显示、误差面板与原始数据记录。"""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import signal
import time
import xml.etree.ElementTree as ET
import cv2
import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
import rclpy
from rclpy.node import Node
from rclpy.executors import ExternalShutdownException
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PointStamped, Point, TransformStamped
from tf2_ros.static_transform_broadcaster import StaticTransformBroadcaster
from rosgraph_msgs.msg import Clock
from std_msgs.msg import String
from visualization_msgs.msg import Marker, MarkerArray


def phase(t, noise):
    """标注验收工况；输入仿真秒及观测噪声标志；返回名称。"""
    if t < 2: return 'A / STATIC ZERO'
    if t < 4: return 'C / LEFT -0.10 m'
    if t < 6: return 'C / RIGHT +0.10 m'
    if t < 8: return 'A / STATIC FAR'
    if t < 28: return 'B / MOVE ZERO'
    if noise: return 'D / MEASUREMENT NOISE'
    return 'E / OCCLUSION & RECOVERY'


class DisplayNode(Node):
    """显示节点可读取真值，但不参与定位解算。"""
    def __init__(self, output, world, case_title=''):
        """初始化订阅和记录；输入输出目录与世界文件；返回节点。"""
        super().__init__('measurement_display')
        self.output, self.run = output, 0
        self.case_title = case_title
        self.buffers = {'truth': {}, 'observation': {}, 'estimate': {}}
        self.latest, self.last_clock, self.last_ns = None, -1, -1
        self.history, self.errors, self.truth_path, self.estimate_path = [], [], [], []
        self.last_receive = time.monotonic()
        self.stale_display = False
        self.log = (output / 'gui_stream.jsonl').open('w', buffering=1) if output else None
        self.markers = self.create_publisher(MarkerArray, '/heading/markers', 10)
        self.create_subscription(PointStamped, '/prism/truth', self.truth, 1000)
        self.create_subscription(String, '/total_station/observation', lambda m: self.receive('observation', json.loads(m.data)), 1000)
        self.create_subscription(String, '/total_station/estimate', lambda m: self.receive('estimate', json.loads(m.data)), 1000)
        self.create_subscription(Clock, '/clock', self.clock, qos_profile_sensor_data)
        self.world = ET.parse(world).getroot().find('world')
        self.station_xyz = [float(v) for v in self.world.findtext(".//plugin[@name='total_station_sensor']/station").split()]
        self.acceptance = self.world.findtext(".//plugin[@name='total_station_sensor']/acceptance", 'false') == 'true'
        # 发布测站坐标关系供RViz使用，不向解算节点提供真值。
        self.tf = StaticTransformBroadcaster(self)
        transform = TransformStamped()
        transform.header.frame_id = 'world'
        transform.child_frame_id = 'station'
        transform.transform.translation.x = self.station_xyz[0]
        transform.transform.translation.y = self.station_xyz[1]
        transform.transform.translation.z = self.station_xyz[2]
        transform.transform.rotation.z = math.sin(0.35 / 2)
        transform.transform.rotation.w = math.cos(0.35 / 2)
        self.tf.sendTransform(transform)
        self.write('start', {'run': self.run})

    def write(self, kind, data):
        """逐条保存实际输入或显示状态；输入类型和数据；返回无。"""
        if self.log:
            self.log.write(json.dumps({'kind': kind, 'run': self.run, **data}, allow_nan=False) + '\n')

    def clock(self, msg):
        """检测仿真时间回退并清除旧运行；输入Clock；返回无。"""
        ns = msg.clock.sec * 1000000000 + msg.clock.nanosec
        if ns < self.last_clock:
            self.run += 1
            self.buffers = {'truth': {}, 'observation': {}, 'estimate': {}}
            self.latest, self.last_ns = None, -1
            self.history, self.errors, self.truth_path, self.estimate_path = [], [], [], []
            clear = Marker(action=Marker.DELETEALL)
            self.markers.publish(MarkerArray(markers=[clear]))
            self.write('reset', {'stamp_ns': ns, 'history_count': 0})
        self.last_clock = ns

    def truth(self, msg):
        """转存棱镜真值；输入PointStamped；返回无。"""
        self.receive('truth', {'stamp_ns': msg.header.stamp.sec*1000000000+msg.header.stamp.nanosec,
                              'frame_id': msg.header.frame_id, 'position': [msg.point.x,msg.point.y,msg.point.z]})

    def receive(self, kind, data):
        """严格按同一整数时间戳配对；输入消息类型和记录；返回无。"""
        self.write(kind, data)
        ns = data['stamp_ns']
        self.buffers[kind][ns] = data
        keys = set.intersection(*(set(b) for b in self.buffers.values()))
        for key in sorted(keys):
            tr, obs, est = [self.buffers[k].pop(key) for k in ['truth','observation','estimate']]
            if key <= self.last_ns: continue
            self.last_ns = key
            self.last_receive = time.monotonic()
            if tr['frame_id'] != 'world' or est['frame_id'] != 'world':
                raise RuntimeError('显示坐标系不一致')
            valid = obs['valid'] and est['valid']
            error = (np.array(est['position'])-tr['position'])*1000 if valid else None
            if valid:
                self.errors.append(error.tolist())
                self.estimate_path.append(est['position'])
            self.truth_path.append(tr['position'])
            e = np.array(self.errors)
            stats = {'n':len(e), 'bias': e.mean(axis=0).tolist() if len(e) else [0]*3,
                     'rmse':float(np.sqrt(np.mean(np.sum(e*e,axis=1)))) if len(e) else 0,
                     'max':float(np.linalg.norm(e,axis=1).max()) if len(e) else 0}
            self.latest = {'stamp_ns':key, 'valid':valid, 'truth':tr['position'],
                           'estimate':est['position'] if valid else None,
                           'error_mm':error.tolist() if valid else None, 'reason':obs['reason'],
                           'phase':self.case_title or (phase(key/1e9,obs['noise']) if self.acceptance else 'NORMAL / HEADING DEMO'), 'stats':stats,
                           'truth_range_m':math.dist(self.station_xyz, tr['position']), 'measured_range_m':obs['range_m'],
                           'truth_offset_m':tr['position'][0], 'pairing':'EXACT', 'frame_id':'world', 'dust':obs.get('dust')}
            self.history.append(self.latest)
            self.write('display', self.latest)
            self.publish_markers()
        # 有界缓存；未匹配记录不冒充当前结果。
        for buffer in self.buffers.values():
            while len(buffer)>1000: buffer.pop(min(buffer))

    def marker(self, identifier, kind, xyz, scale, color):
        """创建world坐标标记；输入ID、类型、位置尺寸颜色；返回Marker。"""
        m=Marker();m.header.frame_id='world';m.ns='heading';m.id=identifier;m.type=kind;m.action=Marker.ADD
        m.pose.position.x,m.pose.position.y,m.pose.position.z=map(float,xyz)
        m.pose.orientation.w=1.0
        m.scale.x,m.scale.y,m.scale.z=map(float,scale)
        m.color.r,m.color.g,m.color.b,m.color.a=map(float,color)
        return m

    def publish_markers(self):
        """用同一配对记录更新RViz，失效时删除当前估计；无入参；返回无。"""
        d=self.latest; markers=[]
        station=[-1.9,5,2.1]; tr=d['truth']; valid=d['valid'] and not self.stale_display
        for identifier,xyz,color in [(1,station,[.2,.8,1,1]),(2,tr,[.2,1,.6,1])]:
            markers.append(self.marker(identifier,Marker.SPHERE,xyz,[.12]*3,color))
        est=self.marker(3,Marker.SPHERE,d['estimate'] or [0,0,0],[.09]*3,[1,.65,.15,1])
        if not valid: est.action=Marker.DELETE
        markers.append(est)
        for identifier,points,color,width in [(4,[station,tr],[.5,.5,.5,1] if self.stale_display else [.2,.9,.5,1] if valid else [1,.2,.2,1],.025),
                                               (5,[[0,0,.03],[0,200,.03]],[.2,.7,.9,1],.035),
                                               (6,self.truth_path,[.2,1,.6,1],.018),(7,self.estimate_path,[1,.65,.15,1],.012)]:
            m=self.marker(identifier,Marker.LINE_STRIP,[0,0,0],[width,0,0],color)
            m.points=[Point(x=float(p[0]),y=float(p[1]),z=float(p[2])) for p in points]
            markers.append(m)
        # 失效时最后有效点只作历史标记，不跟随真实目标。
        m=self.marker(8,Marker.TEXT_VIEW_FACING,[tr[0],tr[1],3.2],[0,0,.22],[1,1,1,1])
        m.text=f"{d['phase']}\n{d['stamp_ns']/1e9:.1f}s / {'WAITING / DATA MISSING' if self.stale_display else 'VALID' if valid else 'INVALID: '+d['reason']}\nworld / m | marker sizes enlarged"
        markers.append(m)
        m=self.marker(9,Marker.TEXT_VIEW_FACING,(self.estimate_path[-1] if self.estimate_path else [0,0,0]),[0,0,.18],[.7,.7,.7,1])
        m.text='LAST VALID (HISTORY)';m.action=Marker.ADD if not valid and self.estimate_path else Marker.DELETE
        markers.append(m)
        # 从实际SDF外观构建RViz设备，显示位置由同一棱镜真值推导且仅供显示。
        identifier=100
        for model in self.world.findall('model'):
            name=model.get('name')
            if name not in ['ebz200h','ts16_station','backsight']: continue
            origin=np.fromstring(model.findtext('pose','0 0 0 0 0 0'),sep=' ')[:3]
            if name=='ebz200h':origin=np.array(tr)-np.fromstring(model.findtext("link[@name='prism_optical_center']/pose"),sep=' ')[:3]
            for link in model.findall('link'):
                lp=np.fromstring(link.findtext('pose','0 0 0 0 0 0'),sep=' ')
                for v in link.findall('visual'):
                    vp=np.fromstring(v.findtext('pose','0 0 0 0 0 0'),sep=' ')
                    g=v.find('geometry'); color=np.fromstring(v.findtext('material/diffuse','.7 .7 .7 1'),sep=' ')
                    if g.find('box') is not None:kind=Marker.CUBE;size=np.fromstring(g.findtext('box/size'),sep=' ')
                    elif g.find('sphere') is not None:kind=Marker.SPHERE;size=np.repeat(2*float(g.findtext('sphere/radius')),3)
                    elif g.find('cylinder') is not None:kind=Marker.CYLINDER;size=[2*float(g.findtext('cylinder/radius'))]*2+[float(g.findtext('cylinder/length'))]
                    else:continue
                    m=self.marker(identifier,kind,origin+lp[:3]+vp[:3],size,color);identifier+=1
                    r,p,y=vp[3:];cr,sr=math.cos(r/2),math.sin(r/2);cp,sp=math.cos(p/2),math.sin(p/2);cy,sy=math.cos(y/2),math.sin(y/2)
                    m.pose.orientation.x=sr*cp*cy-cr*sp*sy;m.pose.orientation.y=cr*sp*cy+sr*cp*sy
                    m.pose.orientation.z=cr*cp*sy-sr*sp*cy;m.pose.orientation.w=cr*cp*cy+sr*sp*sy
                    markers.append(m)
        for y in range(0,201,10):
            m=self.marker(1000+y,Marker.TEXT_VIEW_FACING,[2,y,.2],[0,0,.25],[.8,.8,.8,1]);m.text=f'{y} m';markers.append(m)
        legend = self.marker(1090, Marker.TEXT_VIEW_FACING, [0, 76, 3.1], [0, 0, .48], [1, 1, 1, 1])
        legend.text = 'CYAN: station | GREEN: truth | AMBER: estimate\nRED ray: invalid | world (m) | +Y forward\nSymbols enlarged; positions NOT amplified'
        markers.append(legend)
        arrow = self.marker(1091, Marker.ARROW, [0, 0, 0], [.1, .3, .4], [.2, .7, .9, 1])
        arrow.points = [Point(x=0.0, y=10.0, z=.1), Point(x=0.0, y=13.0, z=.1)]
        markers.append(arrow)
        self.markers.publish(MarkerArray(markers=markers))


class Panel(QtWidgets.QWidget):
    """实际运行的误差面板；记录的是该窗口的真实绘制帧。"""
    def __init__(self,node,record):
        """创建面板及计时器；输入ROS节点和录像开关；返回窗口。"""
        super().__init__();self.node=node;self.record=record;self.writer=None;self.frames=0;self.saved=set();self.previous_capture=None;self.capture_count=0
        self.setWindowTitle('Heading Measurement | Exact-time GUI');self.resize(1280,1020)
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(20)
        self.video_timer=QtCore.QTimer(self);self.video_timer.timeout.connect(self.capture);self.video_timer.start(100)

    def tick(self):
        """处理ROS消息并刷新画面；无入参；返回无。"""
        if not rclpy.ok():
            self.close()
            return
        try:
            for _ in range(15):
                rclpy.spin_once(self.node, timeout_sec=0)
        except ExternalShutdownException:
            self.close()
            return
        pending = any(any(k > self.node.last_ns for k in b) for b in self.node.buffers.values())
        stale = time.monotonic()-self.node.last_receive > .8 or (pending and time.monotonic()-self.node.last_receive > .2)
        if self.node.latest and stale != self.node.stale_display:
            self.node.stale_display = stale
            self.node.write('ui_status', {'stamp_ns': self.node.last_ns, 'waiting': stale})
            self.node.publish_markers()
        self.update()

    def capture(self):
        """保存真实窗口画面与阶段截图；无入参；返回无。"""
        d=self.node.latest
        if not self.node.output or not d:return
        pix=self.grab()
        key=str((d.get('dust') or {}).get('concentration_mg_m3'))+'_'+d['reason']+'_'+d['phase']+('_blocked' if not d['valid'] else '_valid')
        key += '_waiting' if self.node.stale_display else ''
        key += f'_run{self.node.run}'
        if key != self.previous_capture:
            self.previous_capture = key
            self.capture_count += 1
            pix.save(str(self.node.output/f'panel_{self.capture_count:02d}.png'))
        if self.record:
            img=pix.toImage().convertToFormat(QtGui.QImage.Format_RGBA8888)
            ptr=img.bits();ptr.setsize(img.byteCount());array=np.frombuffer(ptr,np.uint8).reshape(img.height(),img.width(),4)
            bgr=cv2.cvtColor(array,cv2.COLOR_RGBA2BGR)
            if self.writer is None:self.writer=cv2.VideoWriter(str(self.node.output/'live_panel.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),10,(img.width(),img.height()))
            self.writer.write(bgr);self.frames+=1

    def paintEvent(self,event):
        """按同一显示记录绘制状态与曲线；输入绘制事件；返回无。"""
        p=QtGui.QPainter(self);p.setRenderHint(QtGui.QPainter.Antialiasing);p.fillRect(self.rect(),QtGui.QColor('#111827'))
        def text(x,y,string,size=15,color='#e5e7eb'):
            """在面板绘制文字；输入位置、内容和样式；返回无。"""
            p.setPen(QtGui.QColor(color));p.setFont(QtGui.QFont('Sans',size));p.drawText(x,y,string)
        text(28,38,'HEADING  /  TOTAL STATION MEASUREMENT',22)
        text(28,67,'Simulation validation  |  world coordinates: m  |  errors: mm  |  LIVE GUI recording, 10 fps',11,'#94a3b8')
        d=self.node.latest
        if not d:text(28,130,'WAITING FOR EXACT-TIMESTAMP PAIR');return
        pending = any(any(k > self.node.last_ns for k in b) for b in self.node.buffers.values())
        stale = time.monotonic()-self.node.last_receive > .8 or (pending and time.monotonic()-self.node.last_receive > .2)
        status='WAITING / DATA MISSING' if stale else 'VALID' if d['valid'] else 'INVALID / '+d['reason']
        text(28,113,d['phase'],18,'#67e8f9');text(800,113,status,18,'#34d399' if d['valid'] and not stale else '#fb7185')
        text(28,146,f"Sample {d['stamp_ns']/1e9:.1f} s | EXACT pair | run {self.node.run} | target: prism optical center",13)
        fmt=lambda a:' / '.join(f'{v:+.6f}' for v in a) if a is not None else 'INVALID — no current estimate'
        text(28,183,'Truth XYZ (m):    '+fmt(d['truth']),16,'#34d399')
        text(28,216,('Historical estimate (m): ' if stale else 'Estimate XYZ (m): ')+fmt(d['estimate']),16,'#fbbf24')
        text(28,249,'Error XYZ (mm):   '+fmt(d['error_mm']),16)
        text(28,282,f"True route offset X: {d['truth_offset_m']:+.3f} m  (NOT measurement error)",14,'#67e8f9')
        s=d['stats'];text(28,319,(f"All valid samples since reset: N={s['n']} | RMSE3D={s['rmse']:.4f} mm | MAX3D={s['max']:.4f} mm" if s['n'] else 'N=0 | RMSE / MAX: N/A (no valid samples)'),14)
        text(28,349,'Bias XYZ (mm): '+(fmt(s['bias']) if s['n'] else 'N/A'),13)
        # 毫米误差图不改变主场景坐标；缺测画断点。
        rect=QtCore.QRectF(70,410,self.width()-110,290)
        p.setPen(QtGui.QColor('#475569'));p.drawRect(rect)
        history=self.node.history[-600:];times=[x['stamp_ns']/1e9 for x in history]
        lo=times[0] if times else 0;hi=max(lo+1,times[-1] if times else 1)
        bound=max(1.0,max((max(abs(v) for v in h['error_mm']) for h in history if h['error_mm'] is not None),default=1)*1.2)
        for v in [-bound,0,bound]:
            y=rect.center().y()-v/bound*rect.height()/2;p.drawLine(QtCore.QPointF(rect.left(),y),QtCore.QPointF(rect.right(),y));text(6,int(y),f'{v:.1f}',10)
        for axis,color in enumerate(['#fb7185','#60a5fa','#34d399']):
            p.setPen(QtGui.QPen(QtGui.QColor(color),2));path=QtGui.QPainterPath();active=False
            for h in history:
                if h['error_mm'] is None:active=False;continue
                x=rect.left()+(h['stamp_ns']/1e9-lo)/(hi-lo)*rect.width();y=rect.center().y()-h['error_mm'][axis]/bound*rect.height()/2
                if active:path.lineTo(x,y)
                else:path.moveTo(x,y);active=True
            p.drawPath(path)
        text(70,390,'ERROR (mm)   X: red   Y: blue   Z: green   |   gaps = invalid observations',12)
        text(70,730,f'{lo:.1f} s',11);text(self.width()-140,730,f'{hi:.1f} s',11)
        text(28,772,'No error-position amplification. RViz marker symbols enlarged for visibility. Noise model is not TS16 certification.',11,'#94a3b8')

        # 粉尘诊断来自同一采样的公开观测；不显示理想斜距。
        observed_text = f"{d['measured_range_m']:.12f}" if d['measured_range_m'] is not None else 'INVALID'
        text(28,990,f"R truth: {d['truth_range_m']:.12f} m | R measured: {observed_text} m",13)
        dust = d.get('dust')
        if dust:
            source = dust.get('psd_source') or {}
            bias = dust.get('bias_m')
            bias_text = f"{bias*1000:+.4f} mm" if bias is not None else 'INVALID'
            text(28,812,f"DUST {'ON' if dust['enabled'] else 'OFF'} | C={dust['concentration_mg_m3']} mg/m3 | bias={bias_text}",14,'#67e8f9')
            text(28,843,f"PSD: {source.get('kind')} / {source.get('reference')}",11)
            text(28,874,f"Model: {dust['model_version']} | {dust['status']} | {dust['reason']}",11)
            flags = ', '.join(dust.get('flags', []))
            text(28,905,'Flags: '+flags[:115],10,'#fbbf24')
            text(28,930,flags[115:],10,'#fbbf24')
            text(28,960,'Uniform-path research model; NOT a calibrated TS16 dust response.',11,'#94a3b8')

    def closeEvent(self,event):
        """关闭录像和记录；输入关闭事件；返回无。"""
        if self.writer:self.writer.release()
        if self.node.output:(self.node.output/'video_metadata.json').write_text(json.dumps({'frames':self.frames,'fps':10,'duration_s':self.frames/10,'source':'actual live Qt window captures'}))
        event.accept()


def main():
    """运行可视化；输入世界文件、输出目录及录像开关；返回无。"""
    parser=argparse.ArgumentParser();parser.add_argument('--world',type=Path,required=True);parser.add_argument('--output',type=Path);parser.add_argument('--record',action='store_true');parser.add_argument('--stop-at',type=float,default=0)
    parser.add_argument('--case-title', default='')
    args,ros=parser.parse_known_args()
    if args.output:args.output.mkdir(parents=True,exist_ok=True)
    app=QtWidgets.QApplication(sys.argv[:1]);rclpy.init(args=ros);node=DisplayNode(args.output,args.world,args.case_title);panel=Panel(node,args.record);panel.show()
    def request_close(signum, frame):
        """信号只请求Qt排队关闭；输入信号和栈帧；返回无。"""
        QtCore.QTimer.singleShot(0, panel.close)
    signal.signal(signal.SIGINT, request_close)
    signal.signal(signal.SIGTERM, request_close)
    stop=QtCore.QTimer();stop.timeout.connect(lambda: panel.close() if args.stop_at and node.latest and node.latest['stamp_ns']/1e9>=args.stop_at else None);stop.start(200)
    app.exec_()
    if node.log:node.log.close()
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()


if __name__=='__main__':main()
