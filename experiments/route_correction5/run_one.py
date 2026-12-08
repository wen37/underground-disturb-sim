#!/usr/bin/env python3
"""为每次闭环试验启动独立的 Gazebo、控制器与记录器。"""
import argparse
import gzip
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import rclpy
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PointStamped, TwistStamped
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from rosidl_runtime_py.convert import message_to_ordereddict
from std_msgs.msg import String
from std_srvs.srv import Empty


CASES = [(0, 0), (.2, 0), (-.2, 0), (0, 5), (0, -5), (.2, -5), (.2, 5)]


def prepare(out, case):
    """输入输出目录与工况号，生成隔离的世界和启动文件，返回启动路径。"""
    share = Path(get_package_share_directory("coal_face_sim"))
    tree = ET.parse(share / "worlds/heading_200m.sdf")
    tree.find(".//physics/real_time_update_rate").text = "2000"
    x, yaw = CASES[case]
    motion = tree.find(".//plugin[@name='heading_motion']")
    for tag, value in dict(closed_loop="true", initial_x=x, initial_yaw=math.radians(yaw)).items():
        ET.SubElement(motion, tag).text = str(value)
    # 强制关闭角距随机误差并隔离所有插件日志。
    for name in ["total_station_sensor", "total_station_sensor_2"]:
        plugin = tree.find(f".//plugin[@name='{name}']")
        for tag in ["noise_enabled", "acceptance"]:
            field = plugin.find(tag)
            if field is None:
                field = ET.SubElement(plugin, tag)
            field.text = "false"
    for plugin in tree.findall(".//plugin"):
        if plugin.find("output") is not None:
            plugin.remove(plugin.find("output"))
    tree.write(out / "world.sdf", encoding="unicode")
    assert not json.loads((share / "dust/lidar_v2/model_config.json").read_text())["enabled"]
    launch = (share / "launch/heading.launch.py").read_text()
    launch = launch.replace("str(share/'worlds/heading_200m.sdf')", repr(str(out / "world.sdf")))
    launch = launch.replace("'gui': LaunchConfiguration('gui'),", "'pause': 'true', 'gui': LaunchConfiguration('gui'),")
    launch = launch.replace("parameters=[LaunchConfiguration('inclinometer_config')]", "parameters=[LaunchConfiguration('inclinometer_config'), {'noise_enabled': False, 'pitch_bias_deg': 0.0, 'roll_bias_deg': 0.0}]")
    path = out / "trial.launch.py"
    path.write_text(launch)
    return path


def run(out, case, mode, worker):
    """输入目录、工况、控制模式和隔离编号，采集一次原始运行并返回状态。"""
    out.mkdir(parents=True, exist_ok=False)
    launch = prepare(out, case)
    os.environ.update(ROS_DOMAIN_ID=str(180 + worker), GAZEBO_MASTER_URI=f"http://127.0.0.1:{12420 + worker}", GAZEBO_MODEL_DATABASE_URI="")
    rclpy.init()
    node = rclpy.create_node("experiment5_recorder")
    topics = {key: String for key in ["/total_station/observation", "/total_station/prism2/observation", "/inclinometer/observation", "/body/estimate", "/correction/decision", "/total_station/raw_observation", "/total_station/prism2/raw_observation"]}
    topics.update({"/correction/command": TwistStamped, "/correction/applied": TwistStamped, "/ground_truth": Odometry, "/prism/truth": PointStamped, "/prism2/truth": PointStamped, "/clock": Clock})
    meta = dict(case=case, mode=mode, initial=CASES[case], domain=180 + worker, status="running")
    processes = []
    latest, counts = {}, {}
    with gzip.open(out / "raw.jsonl.gz", "wt", compresslevel=1) as raw, (out / "launch.log").open("w") as log:
        def record(msg, topic):
            """输入消息和来源，保存全量原始观测及接收时间；无返回值。"""
            value = json.loads(msg.data) if isinstance(msg, String) else message_to_ordereddict(msg)
            if isinstance(msg, String):
                ns = value["stamp_ns"]
            else:
                stamp = msg.clock if isinstance(msg, Clock) else msg.header.stamp
                ns = stamp.sec * 10**9 + stamp.nanosec
            latest[topic] = ns
            counts[topic] = counts.get(topic, 0) + 1
            raw.write(json.dumps(dict(topic=topic, stamp_ns=ns, received_ns=time.monotonic_ns(), message=value)) + "\n")

        for topic, kind in topics.items():
            node.create_subscription(kind, topic, lambda m, t=topic: record(m, t), qos_profile_sensor_data if topic == "/clock" else 10000)
        try:
            for cmd in [["ros2", "launch", str(launch), "gui:=false", "rviz:=false"], [sys.executable, str(Path(__file__).with_name("controller.py")), mode]]:
                processes.append(subprocess.Popen(cmd, stdout=log, stderr=log, start_new_session=True))
            client = node.create_client(Empty, "/unpause_physics")
            deadline = time.monotonic() + 120
            while not (all(node.count_publishers(t) for t in topics) and client.service_is_ready()):
                if time.monotonic() > deadline or any(p.poll() is not None for p in processes):
                    raise RuntimeError("就绪失败 " + repr([t for t in topics if not node.count_publishers(t)]))
                rclpy.spin_once(node, timeout_sec=.1)
            meta["subscriptions"] = node.get_subscriber_names_and_types_by_node("route_correction", "/")
            future = client.call_async(Empty.Request())
            rclpy.spin_until_future_complete(node, future, timeout_sec=10)
            assert future.done() and future.exception() is None
            # 留出终点插值余量，由评价器按真值累计弧长精确截取10 m。
            end_ns = (8 if mode in ["static", "sign"] else 107) * 10**9
            deadline = time.monotonic() + 300
            while min(latest.get(t, 0) for t in ["/body/estimate", "/ground_truth", "/correction/decision"]) < end_ns:
                if time.monotonic() > deadline or any(p.poll() is not None for p in processes):
                    raise RuntimeError("采集提前终止 " + repr(latest))
                rclpy.spin_once(node, timeout_sec=.05)
            meta["status"] = "captured"
        except Exception as exc:
            meta.update(status="failed", reason=repr(exc))
            raise
        finally:
            for proc in processes:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGINT)
            for proc in processes:
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=10)
            meta.update(counts=counts, latest=latest)
            (out / "manifest.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
            node.destroy_node()
            rclpy.shutdown()
    return meta["status"]


if __name__ == "__main__":
    # 解析独立试验参数，拒绝覆盖已存在的运行目录。
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("case", type=int, choices=range(7))
    parser.add_argument("mode", choices=["on", "off", "static", "sign"])
    parser.add_argument("--worker", type=int, default=0)
    args = parser.parse_args()
    print(run(args.out.resolve(), args.case, args.mode, args.worker), flush=True)
