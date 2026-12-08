#!/usr/bin/env python3
"""启动独立Gazebo进程并采集一个60秒异步观测工况。"""
import argparse
import gzip
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import xml.etree.ElementTree as ET
import rclpy
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PointStamped
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from std_srvs.srv import Empty
from rosgraph_msgs.msg import Clock
from rosidl_runtime_py.convert import message_to_ordereddict
from ament_index_python.packages import get_package_share_directory


def prepare(out, cfg):
    """生成隔离世界和启动文件；输入运行目录与参数；返回启动路径。"""
    share = Path(get_package_share_directory('coal_face_sim'))
    tree = ET.parse(share/'worlds/heading_200m.sdf')
    tree.find('.//physics/real_time_update_rate').text = '2000'
    # 重定向两路传感器，保留几何、步长和真值发布率。
    for i, name in enumerate(['total_station_sensor', 'total_station_sensor_2']):
        plugin = tree.find(f".//plugin[@name='{name}']")
        for tag, value in [('output_topic', '/experiment/ideal/p'+str(i)), ('noise_enabled', 'false'), ('acceptance', 'false')]:
            el = plugin.find(tag)
            if el is None:
                el = ET.SubElement(plugin, tag)
            el.text = value
    for plugin in tree.findall('.//plugin'):
        el = plugin.find('output')
        if el is not None:
            plugin.remove(el)
    if cfg['static']:
        motion = tree.find(".//plugin[@name='heading_motion']")
        ET.SubElement(motion, 'motion_enabled').text = 'false'
    tree.write(out/'world.sdf', encoding='unicode')
    (out/'async.json').write_text(json.dumps(cfg, indent=2))
    launch = (share/'launch/heading.launch.py').read_text()
    dust = json.loads((share/'dust/lidar_v2/model_config.json').read_text())
    assert dust.get('enabled') is False, '粉尘默认配置不是关闭状态'
    launch = launch.replace("str(share/'worlds/heading_200m.sdf')", repr(str(out/'world.sdf')))
    launch = launch.replace("'gui': LaunchConfiguration('gui'),", "'pause': 'true', 'gui': LaunchConfiguration('gui'),")
    launch = launch.replace("parameters=[LaunchConfiguration('inclinometer_config')], output='screen')", "parameters=[LaunchConfiguration('inclinometer_config'), {'noise_enabled': False, 'pitch_bias_deg': 0.0, 'roll_bias_deg': 0.0}], output='screen')")
    marker = '        # 联合定位仅消费双棱镜和倾角观测，输出base_link参考点。'
    launch = launch.replace(marker, "        Node(package='coal_face_sim', executable='alternating_observer.py', arguments=['--config', "+repr(str(out/'async.json'))+"], output='screen'),\n"+marker)
    launch = '\n'.join(line for line in launch.splitlines() if "executable='body_position_solver.py'" not in line)
    path = out/'run.launch.py'
    path.write_text(launch)
    return path


def main():
    """隔离采集并保存运行状态；输入目录、时序和工况；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--worker', type=int, default=0)
    args = parser.parse_args()
    cfg = json.loads(args.config)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    launch = prepare(out, cfg)
    os.environ.update(ROS_DOMAIN_ID=str(210+args.worker), GAZEBO_MASTER_URI=f'http://127.0.0.1:{11520+args.worker}', GAZEBO_MODEL_DATABASE_URI='')
    topics = {t: String for t in ['/total_station/raw_observation', '/total_station/prism2/raw_observation', '/total_station/observation',
              '/total_station/prism2/observation', '/inclinometer/observation', '/experiment/async_diagnostic',
              '/experiment/ideal/p0', '/experiment/ideal/p1']}
    topics.update({'/ground_truth': Odometry, '/prism/truth': PointStamped, '/prism2/truth': PointStamped})
    topics['/clock'] = Clock
    rclpy.init()
    node = rclpy.create_node('experiment3_recorder')
    latest = {t: 0 for t in topics}
    counts = {t: 0 for t in topics}
    raw = gzip.open(out/'raw.jsonl.gz', 'wt', encoding='utf-8', compresslevel=1)
    meta = dict(cfg, run_id=out.name, status='running', domain=210+args.worker, master=os.environ['GAZEBO_MASTER_URI'])

    def receive(msg, topic):
        """记录完整原始消息；输入消息及话题；返回无。"""
        value = json.loads(msg.data) if isinstance(msg, String) else message_to_ordereddict(msg)
        if isinstance(msg, Clock):
            ns = msg.clock.sec*1000000000+msg.clock.nanosec
        else:
            ns = value['stamp_ns'] if isinstance(msg, String) else msg.header.stamp.sec*1000000000+msg.header.stamp.nanosec
        latest[topic] = ns
        if 100000000 <= ns <= 60000000000:
            raw.write(json.dumps({'run_id':out.name, 'topic':topic, 'stamp_ns':ns, 'receive_monotonic_ns':time.monotonic_ns(), 'message':value}, ensure_ascii=False)+'\n')
            counts[topic] += 1

    for topic, kind in topics.items():
        node.create_subscription(kind, topic, lambda m, t=topic: receive(m, t), qos_profile_sensor_data if topic == '/clock' else 10000)
    process = None
    start = time.monotonic()
    with (out/'launch.log').open('w') as log:
        try:
            process = subprocess.Popen(['ros2', 'launch', str(launch), 'gui:=false', 'rviz:=false'], stdout=log, stderr=log, start_new_session=True)
            client = node.create_client(Empty, '/unpause_physics')
            deadline = time.monotonic()+120
            while time.monotonic()<deadline:
                rclpy.spin_once(node, timeout_sec=.1)
                if all(node.count_publishers(t)>0 for t in topics) and client.service_is_ready():
                    break
                assert process.poll() is None, '启动退出'
            else:
                raise TimeoutError('发布器未就绪')
            for _ in range(20):
                rclpy.spin_once(node, timeout_sec=.1)
            future = client.call_async(Empty.Request())
            rclpy.spin_until_future_complete(node, future, timeout_sec=10)
            assert future.done(), '解除暂停失败'
            deadline = time.monotonic()+300
            while time.monotonic()<deadline:
                rclpy.spin_once(node, timeout_sec=.01)
                if all(latest[t]>=61000000000 for t in ['/ground_truth', '/prism/truth', '/prism2/truth', '/inclinometer/observation', '/experiment/ideal/p0', '/experiment/ideal/p1']):
                    break
                assert process.poll() is None, '运行提前退出'
            else:
                raise TimeoutError('60秒采集未完成')
            meta['publisher_counts'] = {t: node.count_publishers(t) for t in topics}
            meta['async_subscriptions'] = node.get_subscriber_names_and_types_by_node('alternating_observer', '/')
            meta['status'] = 'captured'
        except Exception as error:
            meta.update(status='failed', error=repr(error))
            raise
        finally:
            if process is not None and process.poll() is None:
                os.killpg(process.pid, signal.SIGINT)
                try:
                    process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=10)
            raw.close()
            meta.update(counts=counts, elapsed_wall_s=time.monotonic()-start)
            (out/'manifest.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
            node.destroy_node()
            rclpy.shutdown()
    print(out.name, meta['status'], flush=True)


if __name__ == '__main__':
    main()
