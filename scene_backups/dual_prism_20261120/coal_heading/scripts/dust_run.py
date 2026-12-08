#!/usr/bin/env python3
"""使用安装后的节点执行粉尘实机仿真链路，保留逐消息日志。"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import xml.etree.ElementTree as ET
import rclpy
from std_msgs.msg import String
from geometry_msgs.msg import PointStamped
from nav_msgs.msg import Odometry
from ament_index_python.packages import get_package_share_directory, get_package_prefix


def main():
    """运行一个可复现工况；输入输出、配置、GUI和重置选项；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=['off', 'zero', 'fixed', 'sequence'], default='off')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--world', type=Path)
    parser.add_argument('--case-title', default='')
    parser.add_argument('--no-noise', action='store_true')
    parser.add_argument('--gui', action='store_true')
    parser.add_argument('--reset-at', type=float, default=0)
    parser.add_argument('--duration', type=float, default=102)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    share = Path(get_package_share_directory('coal_face_sim'))
    prefix = Path(get_package_prefix('coal_face_sim'))
    executable = prefix/'lib/coal_face_sim'
    config = (args.config or share/f'config/dust/{args.case}.json').resolve()
    (out/'dust_config.json').write_bytes(config.read_bytes())
    tree = ET.parse(args.world or share/'worlds/heading_overview.sdf')
    tree.find('.//physics/real_time_update_rate').text = '500' if args.gui else '1000'
    for name in ['heading_motion', 'total_station_sensor']:
        plugin = tree.find(f".//plugin[@name='{name}']")
        if plugin is None:
            if args.world:
                continue
            raise RuntimeError('默认世界缺少插件：'+name)
        value = plugin.find('acceptance')
        if value is None:
            value = ET.SubElement(plugin, 'acceptance')
        value.text = 'false' if args.world else 'true'
        if name == 'total_station_sensor':
            ET.SubElement(plugin, 'noise_enabled').text = 'false' if args.no_noise else 'true'
    tree.write(out/'world.sdf', encoding='unicode')
    os.environ.update(ROS_DOMAIN_ID='163', GAZEBO_MASTER_URI='http://127.0.0.1:11363', GAZEBO_MODEL_DATABASE_URI='',
                      GAZEBO_MODEL_PATH=str(share/'scenarios/coal_face_v1/models'), GAZEBO_PLUGIN_PATH=str(prefix/'lib'))
    env = os.environ.copy()
    rclpy.init()
    node = rclpy.create_node('dust_evaluator')
    processes, last, generations = [], {}, {}
    latest, graph = {}, {}
    stream = (out/'stream.jsonl').open('w', buffering=1)

    def store(kind, data):
        """记录每个话题独立时间代次，避免重置时交错消息混淆；输入类型和数据；返回无。"""
        ns = data['stamp_ns']
        if ns < last.get(kind, -1):
            generations[kind] = generations.get(kind, 0)+1
        last[kind] = ns
        latest[kind] = data
        stream.write(json.dumps({'kind': kind, 'run': generations.get(kind, 0), **data}, allow_nan=False)+'\n')

    def truth(msg):
        """记录独立棱镜真值；输入PointStamped；返回无。"""
        store('truth', {'stamp_ns': msg.header.stamp.sec*10**9+msg.header.stamp.nanosec,
                        'position': [msg.point.x, msg.point.y, msg.point.z], 'frame_id': msg.header.frame_id})

    def body(msg):
        """记录机身真值以确认扰动不改变运动；输入Odometry；返回无。"""
        p = msg.pose.pose.position
        store('body', {'stamp_ns': msg.header.stamp.sec*10**9+msg.header.stamp.nanosec, 'position': [p.x, p.y, p.z]})

    topics = {'raw': '/total_station/raw_observation', 'observation': '/total_station/observation',
              'diagnostic': '/dust/diagnostic', 'estimate': '/total_station/estimate', 'route': '/heading/route_status'}
    for kind, topic in topics.items():
        node.create_subscription(String, topic, lambda m, k=kind: store(k, json.loads(m.data)), 2000)
    node.create_subscription(PointStamped, '/prism/truth', truth, 2000)
    node.create_subscription(Odometry, '/ground_truth', body, 2000)
    reset_sent = False
    with (out/'runtime.log').open('w') as log:
        def start(command):
            """启动并记录本次子进程；输入参数列表；返回无。"""
            processes.append(subprocess.Popen(command, env=env, stdout=log, stderr=log, start_new_session=True))

        try:
            start([str(executable/'dust_observer.py'), '--config', str(out/'dust_config.json')])
            start([str(executable/'station_solver.py')])
            start([str(executable/'route_monitor.py'), '--config', str(share/'config/heading_route.json')])
            if args.gui:
                start([str(executable/'measurement_gui.py'), '--world', str(out/'world.sdf'), '--output', str(out/'gui'), '--case-title', args.case_title])
                start(['rviz2', '-d', str(share/'config/heading_measurement.rviz'), '--ros-args', '-p', 'use_sim_time:=true'])
            deadline = time.monotonic()+20
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=.1)
                display_ready = not args.gui or all(
                    any(i.node_name == 'measurement_display' for i in node.get_subscriptions_info_by_topic(topic))
                    for topic in ['/prism/truth', '/total_station/observation', '/total_station/estimate'])
                if display_ready and len(node.get_publishers_info_by_topic('/total_station/observation')) == 1 and node.get_publishers_info_by_topic('/heading/route_status'):
                    break
            else:
                raise RuntimeError('测量或GUI订阅未就绪，未启动仿真')
            # 仿真尚未启动，继续发现DDS端点，不消耗任何仿真采样时刻。
            ready_until = time.monotonic()+2
            while time.monotonic() < ready_until:
                rclpy.spin_once(node, timeout_sec=.05)
            start(['gzserver', str(out/'world.sdf'), '-s', 'libgazebo_ros_init.so', '-s', 'libgazebo_ros_factory.so'])
            if args.gui:
                start(['gzclient'])
            deadline = time.monotonic()+args.duration*4+120
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=.005)
                ns = last.get('raw', 0)
                if ns > 5e9 and not graph:
                    for topic in [*topics.values(), '/prism/truth', '/ground_truth']:
                        graph[topic] = {'publishers': [i.node_name for i in node.get_publishers_info_by_topic(topic)],
                                        'subscribers': [i.node_name for i in node.get_subscriptions_info_by_topic(topic)]}
                if args.reset_at and not reset_sent and ns >= args.reset_at*1e9:
                    subprocess.run(['gz', 'world', '-r'], env=env, check=True, stdout=log, stderr=log)
                    reset_sent = True
                required_run = 1 if args.reset_at else 0
                if all(last.get(k, 0) >= args.duration*1e9 and generations.get(k, 0) >= required_run for k in ['raw', 'observation', 'diagnostic', 'estimate', 'route', 'truth']):
                    break
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError('本次仿真进程提前退出，见runtime.log')
            else:
                raise RuntimeError('采样完成超时')
            # 先冻结仿真并排空DDS消息，避免GUI多收尾帧而评价端提前停止。
            subprocess.run(['gz', 'world', '-p', '1'], env=env, check=True, stdout=log, stderr=log)
            drain_until = time.monotonic()+2
            while time.monotonic() < drain_until:
                rclpy.spin_once(node, timeout_sec=.01)
            (out/'graph.json').write_text(json.dumps(graph, indent=2))
            (out/'run.json').write_text(json.dumps({'case': args.case, 'no_noise': args.no_noise, 'gui': args.gui,
                                                   'reset_at': args.reset_at, 'last_ns': last, 'generations': generations,
                                                   'seed': 20261118, 'installed_prefix': str(prefix),
                                                   'world_source': str(args.world) if args.world else None, 'case_title': args.case_title}, indent=2))
        finally:
            exit_codes = []
            for p in reversed(processes):
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGINT)
                    try:
                        p.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        os.killpg(p.pid, signal.SIGTERM)
                        try:
                            p.wait(timeout=8)
                        except subprocess.TimeoutExpired:
                            os.killpg(p.pid, signal.SIGKILL)
                            p.wait(timeout=5)
                exit_codes.append({'command': p.args, 'returncode': p.returncode})
            (out/'process_exit.json').write_text(json.dumps(exit_codes, indent=2))
            stream.close()
            node.destroy_node()
            rclpy.shutdown()
    print('运行完成：'+str(out), flush=True)


if __name__ == '__main__':
    main()
