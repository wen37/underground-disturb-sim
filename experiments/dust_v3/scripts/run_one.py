#!/usr/bin/env python3
"""启动独立Gazebo进程并采集一个v3粉尘工况。"""
import argparse
import fcntl
import gzip
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import xml.etree.ElementTree as ET
import rclpy
from geometry_msgs.msg import PointStamped
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from std_srvs.srv import Empty
from rosidl_runtime_py.convert import message_to_ordereddict
from ament_index_python.packages import get_package_share_directory


def prepare(out, cfg):
    """生成隔离世界和启动文件；输入运行目录与参数；返回启动路径。"""
    share = Path(get_package_share_directory('coal_face_sim'))
    tree = ET.parse(share/'worlds/heading_200m.sdf')
    tree.find('.//physics/real_time_update_rate').text = '4000'
    # 只重定向两路传感器，不修改几何、轨迹、步长和真值发布率。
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
    tree.write(out/'world.sdf', encoding='unicode')
    (out/'noise.json').write_text(json.dumps(cfg, indent=2))
    (out/'dust.json').write_text(json.dumps(cfg['dust'], indent=2))
    launch = (share/'launch/heading.launch.py').read_text()
    launch = launch.replace("str(share/'worlds/heading_200m.sdf')", repr(str(out/'world.sdf')))
    launch = launch.replace("'gui': LaunchConfiguration('gui'),", "'pause': 'true', 'gui': LaunchConfiguration('gui'),")
    launch = launch.replace("parameters=[LaunchConfiguration('inclinometer_config')], output='screen')", "parameters=[LaunchConfiguration('inclinometer_config'), {'noise_enabled': False}], remappings=[('/inclinometer/observation', '/experiment/ideal/p2')], output='screen')")
    marker = '        # 联合定位仅消费双棱镜和倾角观测，输出base_link参考点。'
    launch = launch.replace(marker, "        Node(package='coal_face_sim', executable='gaussian_observer.py', arguments=['--config', "+repr(str(out/'noise.json'))+"], output='screen'),\n"+marker)
    path = out/'run.launch.py'
    path.write_text(launch)
    return path


def main():
    """隔离采集并保存运行状态；输入目录、种子和工况；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--worker', type=int, default=0)
    args = parser.parse_args()
    # 只允许本实验的一组场景占用隔离域和端口。
    run_lock = (Path(__file__).resolve().parents[1] / 'run.lock').open('w')
    fcntl.flock(run_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    cfg = json.loads(args.config)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    launch = prepare(out, cfg)
    os.environ.update(ROS_DOMAIN_ID=str(169+args.worker), GAZEBO_MASTER_URI=f'http://127.0.0.1:{11369+args.worker}', GAZEBO_MODEL_DATABASE_URI='')
    topics = {t: String for t in ['/total_station/raw_observation', '/total_station/prism2/raw_observation', '/total_station/observation',
              '/total_station/prism2/observation', '/inclinometer/observation', '/body/estimate', '/experiment/noise_diagnostic',
              '/experiment/ideal/p0', '/experiment/ideal/p1', '/experiment/ideal/p2', '/dust/diagnostic', '/dust/prism2/diagnostic']}
    topics.update({'/ground_truth': Odometry, '/prism/truth': PointStamped, '/prism2/truth': PointStamped})
    rclpy.init()
    node = rclpy.create_node('dust_v3_recorder')
    latest = {t: 0 for t in topics}
    counts = {t: 0 for t in topics}
    raw = gzip.open(out/'raw.jsonl.gz', 'wt', encoding='utf-8', compresslevel=1)
    meta = dict(cfg, physics_real_time_update_rate=4000, run_id=out.name, status='running', domain=169+args.worker, master=os.environ['GAZEBO_MASTER_URI'])

    def receive(msg, topic):
        """记录完整原始消息；输入消息及话题；返回无。"""
        value = json.loads(msg.data) if isinstance(msg, String) else message_to_ordereddict(msg)
        ns = value['stamp_ns'] if isinstance(msg, String) else msg.header.stamp.sec*1000000000+msg.header.stamp.nanosec
        latest[topic] = ns
        if 0 <= ns < int((cfg['start_s'] + cfg['duration_s'])*1e9):
            raw.write(json.dumps({'run_id':out.name, 'topic':topic, 'stamp_ns':ns, 'message':value}, ensure_ascii=False)+'\n')
            counts[topic] += 1

    for topic, kind in topics.items():
        node.create_subscription(kind, topic, lambda m, t=topic: receive(m, t), 10000)
    process = None
    start = time.monotonic()
    with (out/'launch.log').open('w') as log:
        try:
            process = subprocess.Popen(['ros2', 'launch', str(launch), 'gui:=false', 'rviz:=false', 'dust_config:='+str(out/'dust.json')], stdout=log, stderr=log, start_new_session=True)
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
            deadline = time.monotonic()+cfg['duration_s']*5+120
            while time.monotonic()<deadline:
                rclpy.spin_once(node, timeout_sec=.01)
                if all(v>=int((cfg['start_s']+cfg['duration_s']+0.2)*1e9) for v in latest.values()):
                    break
                assert process.poll() is None, '运行提前退出'
            else:
                raise TimeoutError('仿真窗口采集未完成')
            meta['solver_subscriptions'] = node.get_subscriber_names_and_types_by_node('body_position_solver', '/')
            meta['noise_subscriptions'] = node.get_subscriber_names_and_types_by_node('gaussian_observer', '/')
            meta['graph'] = {t: {'type': str(k), 'publishers': [i.node_name for i in node.get_publishers_info_by_topic(t)], 'subscribers': [i.node_name for i in node.get_subscriptions_info_by_topic(t)]} for t,k in topics.items()}
            meta['last_ns'] = latest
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
            meta.update(counts=counts, elapsed_wall_s=time.monotonic()-start,
                        process_exit_code=process.returncode if process else None,
                        stop_reason='completed_window' if meta['status'] == 'captured' else 'failure')
            (out/'manifest.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
            node.destroy_node()
            rclpy.shutdown()
    # 采集完立即验证窗口完整性、真值隔离和数值残差，失败保留原始记录。
    meta['status'] = 'evaluating'
    (out/'manifest.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    from evaluate_results import evaluate, load_run
    reference_root = Path(__file__).resolve().parents[3]
    route = json.loads((reference_root/'src/coal_heading/config/heading_route.json').read_text())
    result = evaluate(out, route)
    gate = result[5]
    passed = (gate['complete'] and gate['valid'] and not gate['truth_leak'] and not gate['duplicates']
              and gate['max_residual_m'] <= 1e-10 and gate['max_independent_range_residual_m'] <= 1e-10
              and gate['unique_publishers'] and gate['solver_isolated'])
    # 与同种子基线逐消息对照，验证调度速度不改变科学输入。
    baseline_path = out.parent / f"B_n{int(cfg['range'])}_c0_s{cfg['seed']}"
    if out.name.startswith(('B_', 'D_')) and baseline_path != out and (baseline_path/'manifest.json').exists():
        baseline_meta, baseline_data = load_run(baseline_path)
        current_data = result[6]
        compare_topics = ['/total_station/raw_observation', '/total_station/prism2/raw_observation',
                          '/experiment/ideal/p0', '/experiment/ideal/p1', '/inclinometer/observation', '/ground_truth']
        gate['paired_inputs_identical'] = all(current_data[t] == baseline_data[t] for t in compare_topics)
        passed = passed and gate['paired_inputs_identical']
    # 不同种子之间也必须保持相同的理想几何轨迹。
    geometry_baseline = out.parent / 'B_n0_c0_s0'
    if out.name.startswith(('B_', 'D_')) and geometry_baseline != out and (geometry_baseline/'manifest.json').exists():
        _, geometry_data = load_run(geometry_baseline)
        gate['geometry_identical_all_seeds'] = all(result[6][t] == geometry_data[t] for t in
            ['/experiment/ideal/p0', '/experiment/ideal/p1', '/ground_truth'])
        passed = passed and gate['geometry_identical_all_seeds']
    # 单次动态运行也验证六段浓度及回零恢复，避免只在批次末尾发现错误。
    if out.name.startswith('D_'):
        observations = result[3]
        schedule = [0, 300, 800, 1500, 500, 0]
        gate['dynamic_concentration_correct'] = all(row.concentration_mg_m3 == schedule[min(5, int(row.sim_time_s//20))]
                                                    for row in observations.itertuples())
        final_observations = observations[observations.sim_time_s >= 100]
        gate['dynamic_zero_bias_restored'] = len(final_observations) == 400 and bool((final_observations.injected_bias_m == 0).all())
        final_positions = {ns: value for ns, value in result[6]['/body/estimate'].items() if ns >= int((cfg['start_s']+100)*1e9)}
        recovery = [sum((a-b)**2 for a,b in zip(value['position'], baseline_data['/body/estimate'][ns]['position']))**.5
                    for ns,value in final_positions.items()]
        gate['dynamic_recovery_max_m'] = max(recovery)
        gate['dynamic_position_recovered'] = len(recovery) == 200 and max(recovery) <= 1e-10
        passed = passed and all(gate[key] for key in ['dynamic_concentration_correct', 'dynamic_zero_bias_restored', 'dynamic_position_recovered'])
    (out/'run_gate.json').write_text(json.dumps(dict(passed=passed, checks=gate), indent=2))
    if not passed:
        meta.update(status='failed', error='per-run evaluation failed')
        (out/'manifest.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
        raise RuntimeError('工况验收失败，见run_gate.json')
    meta['status'] = 'captured'
    (out/'manifest.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(out.name, meta['status'], 'gate passed', flush=True)


if __name__ == '__main__':
    main()
