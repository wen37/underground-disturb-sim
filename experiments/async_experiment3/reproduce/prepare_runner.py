"""基于已验证的独立Gazebo采集流程生成异步实验运行器。"""
from pathlib import Path


def main():
    """转换采集流程；无入参；返回无。"""
    stage = Path(__file__).resolve().parent
    text = (stage.parent / 'experiment2/run_one.py').read_text(encoding='utf-8')
    text = text.replace('一个60秒噪声工况', '一个60秒异步观测工况')
    text = text.replace("tree.write(out/'world.sdf'", "if cfg['static']:\n        motion = tree.find(\".//plugin[@name='heading_motion']\")\n        ET.SubElement(motion, 'motion_enabled').text = 'false'\n    tree.write(out/'world.sdf'")
    text = text.replace("'noise.json'", "'async.json'")
    text = text.replace("'gaussian_observer.py'", "'alternating_observer.py'")
    text = text.replace("parameters=[LaunchConfiguration('inclinometer_config'), {'noise_enabled': False}], remappings=[('/inclinometer/observation', '/experiment/ideal/p2')]", "parameters=[LaunchConfiguration('inclinometer_config'), {'noise_enabled': False, 'pitch_bias_deg': 0.0, 'roll_bias_deg': 0.0}]")
    text = text.replace("path = out/'run.launch.py'", "launch = '\\n'.join(line for line in launch.splitlines() if \"executable='body_position_solver.py'\" not in line)\n    path = out/'run.launch.py'")
    text = text.replace('190+args.worker', '210+args.worker').replace('11400+args.worker', '11520+args.worker')
    text = text.replace("'/body/estimate', '/experiment/noise_diagnostic',", "'/experiment/async_diagnostic',")
    text = text.replace(", '/experiment/ideal/p2'", '')
    text = text.replace("'experiment2_recorder'", "'experiment3_recorder'")
    text = text.replace("'message':value", "'receive_monotonic_ns':time.monotonic_ns(), 'message':value")
    text = text.replace("if all(v>=61000000000 for v in latest.values()):", "if all(latest[t]>=61000000000 for t in ['/ground_truth', '/prism/truth', '/prism2/truth', '/inclinometer/observation', '/experiment/ideal/p0', '/experiment/ideal/p1']):")
    text = text.replace("meta['solver_subscriptions'] = node.get_subscriber_names_and_types_by_node('body_position_solver', '/')", "meta['publisher_counts'] = {t: node.count_publishers(t) for t in topics}")
    text = text.replace("meta['noise_subscriptions'] = node.get_subscriber_names_and_types_by_node('gaussian_observer', '/')", "meta['async_subscriptions'] = node.get_subscriber_names_and_types_by_node('alternating_observer', '/')")
    (stage / 'run_one.py').write_text(text, encoding='utf-8')


if __name__ == '__main__':
    main()
