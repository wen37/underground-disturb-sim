#!/usr/bin/env python3
"""隔离启动场景，完整采集双棱镜观测与独立真值。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
import uuid

import rclpy
from rclpy.serialization import serialize_message
from rosidl_runtime_py.convert import message_to_ordereddict
from nav_msgs.msg import Odometry
from geometry_msgs.msg import PointStamped
from std_msgs.msg import String
from std_srvs.srv import Empty
from ament_index_python.packages import get_package_share_directory, get_package_prefix


def main():
    """保存原始消息及配置，运行60秒；无入参；返回无。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=Path.cwd()/'prism_interface_runs')
    args = parser.parse_args()
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    run_id = 'prism_interfaces_' + uuid.uuid4().hex[:10]
    out = root / run_id
    out.mkdir()
    share = Path(get_package_share_directory('coal_face_sim'))
    prefix = Path(get_package_prefix('coal_face_sim'))
    snapshot = out / 'snapshot'
    snapshot.mkdir()
    manifest = {}
    for relative in ['config/heading_reference.json', 'config/inclinometer.yaml', 'config/heading_route.json',
                     'worlds/heading_200m.sdf', 'launch/heading.launch.py', 'dust/lidar_v2/model_config.json']:
        source = share / relative
        dest = snapshot / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        manifest[relative] = hashlib.sha256(source.read_bytes()).hexdigest()
    for name in ['body_position_solver.py', 'inclinometer.py', 'dust_observer.py', 'station_solver.py']:
        source = prefix / 'lib/coal_face_sim' / name
        shutil.copy2(source, snapshot / name)
        manifest[name] = hashlib.sha256(source.read_bytes()).hexdigest()
    # 只在实验副本中暂停启动；安装目录与源码完全保留。
    launch = (share / 'launch/heading.launch.py').read_text()
    launch = launch.replace("'gui': LaunchConfiguration('gui'), 'params_file'", "'pause': 'true', 'gui': LaunchConfiguration('gui'), 'params_file'")
    assert "'pause': 'true'" in launch
    launch_path = out / 'experiment.launch.py'
    launch_path.write_text(launch)
    topics = {
        '/total_station/observation': String,
        '/total_station/prism2/observation': String,
        '/inclinometer/observation': String,
        '/body/estimate': String,
        '/ground_truth': Odometry,
        '/prism/truth': PointStamped,
        '/prism2/truth': PointStamped,
        '/total_station/raw_observation': String,
        '/total_station/prism2/raw_observation': String,
    }
    rclpy.init()
    node = rclpy.create_node('prism_interface_recorder')
    seen = {topic: [] for topic in topics}
    raw = (out / 'raw_messages.jsonl').open('w', buffering=1)

    def receive(msg, topic):
        """原样记录消息并记录采样时间；输入消息与话题；返回无。"""
        data = message_to_ordereddict(msg)
        if isinstance(msg, String):
            parsed = json.loads(msg.data)
            ns = parsed['stamp_ns']
        else:
            ns = msg.header.stamp.sec * 1000000000 + msg.header.stamp.nanosec
        seen[topic].append(ns)
        raw.write(json.dumps({'run_id': run_id, 'topic': topic, 'stamp_ns': ns,
                              'arrival_monotonic': time.monotonic(), 'message': data}, ensure_ascii=False) + '\n')

    for topic, kind in topics.items():
        node.create_subscription(kind, topic, lambda msg, t=topic: receive(msg, t), 10000)
    env = os.environ.copy()
    env.update(GAZEBO_MASTER_URI='http://127.0.0.1:11381', GAZEBO_MODEL_DATABASE_URI='')
    meta = {'run_id': run_id, 'domain': os.environ['ROS_DOMAIN_ID'], 'hashes': manifest,
            'window_ns': [100000000, 60000000000], 'expected_samples': 600,
            'position_threshold_m': 1e-8, 'attitude_threshold_rad': 1e-6,
            'p2_truth': 'direct_gazebo_link_world_pose', 'status': 'running'}
    (out / 'manifest.json').write_text(json.dumps(meta, indent=2))
    process = None
    with (out / 'launch.log').open('w') as log:
        try:
            process = subprocess.Popen(['ros2', 'launch', str(launch_path), 'gui:=false', 'rviz:=false'],
                                       env=env, stdout=log, stderr=log, start_new_session=True)
            client = node.create_client(Empty, '/unpause_physics')
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=.1)
                ready = all(node.count_publishers(topic) > 0 for topic in topics)
                if ready and client.service_is_ready():
                    break
                assert process.poll() is None, '仿真启动提前退出'
            else:
                raise TimeoutError('发布节点或启动服务未就绪')
            # DDS发现完成后留出握手时间，仿真仍处于暂停状态。
            for _ in range(30):
                rclpy.spin_once(node, timeout_sec=.1)
            future = client.call_async(Empty.Request())
            rclpy.spin_until_future_complete(node, future, timeout_sec=10)
            assert future.done(), '解除暂停失败'
            print('RUNNING', run_id, flush=True)
            deadline = time.monotonic() + 240
            next_progress = 10
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=.02)
                latest = max(seen['/ground_truth'], default=0) / 1e9
                if latest >= next_progress:
                    print('SIM_SECONDS', latest, flush=True)
                    next_progress += 10
                # 多采1秒，确保60秒时刻异步消息全部送达，不改变统计窗口。
                if latest >= 61 and max(seen['/body/estimate'], default=0) >= 60000000000:
                    break
                assert process.poll() is None, '仿真运行提前退出'
            else:
                raise TimeoutError('采集未达到目标时间')
            meta['solver_subscriptions'] = node.get_subscriber_names_and_types_by_node('body_position_solver', '/')
            assert not any(t in ['/ground_truth', '/prism/truth', '/prism2/truth']
                           for t, _ in meta['solver_subscriptions'])
            meta['publishers'] = {topic: [info.node_name for info in node.get_publishers_info_by_topic(topic)]
                                  for topic in topics}
            meta['counts_total'] = {t: len(v) for t, v in seen.items()}
            meta['status'] = 'captured'
        except Exception as error:
            meta.update(status='failed', error=repr(error))
            raise
        finally:
            if process is not None and process.poll() is None:
                os.killpg(process.pid, signal.SIGINT)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=10)
            raw.close()
            (out / 'manifest.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
            node.destroy_node()
            rclpy.shutdown()
    (root / 'latest_run.txt').write_text(out.name)
    print('CAPTURED', out, flush=True)


if __name__ == '__main__':
    main()
