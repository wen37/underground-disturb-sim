"""由只读归档生成独立直线场景，去除旧雷达和靶板。"""
import argparse
import shutil
from pathlib import Path
import xml.etree.ElementTree as ET


def prepare(archive, output):
    """复制必要资源并生成世界；输入归档与新包路径；返回世界文件路径。"""
    models = archive / 'support/coal_face_sim/scenarios/coal_face_v1/models'
    for model in ['subt_tunnel_tile_5', 'subt_tunnel_tile_blocker']:
        destination = output / 'models' / model
        if not destination.exists():
            shutil.copytree(models / model, destination)
    tree = ET.parse(archive / 'scenes/S01_subt_heading/world/scene.sdf')
    world = tree.getroot().find('world')
    world.set('name', 'total_station_straight_v3')
    physics = world.find('physics')
    physics.find('real_time_update_rate').text = '1000'
    physics.find('real_time_factor').text = '1'
    robot = world.find("model[@name='robot_01']")
    robot.find('pose').text = '0 20 1.349 0 0 0'
    motion = robot.find("plugin[@name='heading_trajectory']")
    robot.remove(motion)
    motion = ET.SubElement(robot, 'plugin', name='straight_motion', filename='libts_straight_motion.so')
    ET.SubElement(motion, 'speed').text = '0.1'
    ET.SubElement(motion, 'duration').text = '50'
    # 保留安装位置，但将大靶板改成示意棱镜球体。
    target = robot.find("link[@name='target_link']")
    for element in list(target):
        if element.tag == 'collision':
            target.remove(element)
    geometry = target.find('visual/geometry')
    geometry.clear()
    ET.SubElement(ET.SubElement(geometry, 'sphere'), 'radius').text = '.04'
    p3d = robot.find("plugin[@name='heading_body_truth']")
    p3d.find('ros/namespace').text = '/total_station'
    p3d.find('ros/remapping').text = 'odom:=body_truth'
    station = world.find("model[@name='station_01']")
    station.find('pose').text = '0 5 0 0 0 0'
    for link in station.findall('link'):
        for sensor in link.findall('sensor'):
            link.remove(sensor)
    # 场景无需旧雷达状态广播；观测由独立角距模型生成。
    for plugin in world.findall('plugin'):
        world.remove(plugin)
    path = output / 'world.sdf'
    ET.indent(tree, space='  ')
    tree.write(path, encoding='unicode')
    return path


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive', type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.archive, Path(__file__).resolve().parent))
