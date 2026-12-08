"""根据公开总体尺寸生成连续直巷及简化分部件设备。"""
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def add(parent, tag, text=None, **attrs):
    """创建XML元素；输入父节点、标签及属性；返回新节点。"""
    node = ET.SubElement(parent, tag, attrs)
    if text is not None:
        node.text = str(text)
    return node


def box(link, name, xyz, size, color, collision=True):
    """创建盒体外观及可选碰撞；输入位置尺寸颜色；返回无。"""
    for kind in (['collision', 'visual'] if collision else ['visual']):
        node = add(link, kind, name=name + '_' + kind)
        add(node, 'pose', ' '.join(map(str, xyz)) + ' 0 0 0')
        add(add(add(node, 'geometry'), 'box'), 'size', ' '.join(map(str, size)))
        if kind == 'visual':
            material = add(node, 'material')
            add(material, 'ambient', color)
            add(material, 'diffuse', color)


def model(world, name, xyz):
    """创建静态模型；输入世界、名称和位置；返回模型与链接。"""
    m = add(world, 'model', name=name)
    add(m, 'static', 'true')
    add(m, 'pose', ' '.join(map(str, xyz)) + ' 0 0 0')
    return m, add(m, 'link', name='base_link')


def main():
    """生成世界、配置与启动入口；无入参；返回无。"""
    root = Path(__file__).resolve().parents[1]
    # 外廓来自厂家；部件划分和安装坐标为可追溯的研究假设。
    parts = [
        ['left_track', [-1.05, -0.5, 0.4], [0.6, 6.0, 0.8], '0.12 0.14 0.16 1'],
        ['right_track', [1.05, -0.5, 0.4], [0.6, 6.0, 0.8], '0.12 0.14 0.16 1'],
        ['body', [0, -1.45, 1.3], [2.4, 6.5, 1.4], '0.9 0.58 0.06 1'],
        ['rear_conveyor', [0, -4.8, 0.7], [0.8, 2, 0.35], '0.3 0.32 0.34 1'],
        ['apron', [0, 2.8, 0.22], [3.2, 1.6, 0.44], '0.85 0.5 0.05 1'],
        ['cutting_arm', [0, 3.2, 1.65], [0.65, 3.0, 0.65], '0.95 0.65 0.06 1'],
        ['cutting_head', [0, 5.15, 1.78], [1.2, 1.3, 1.3], '0.28 0.3 0.32 1'],
        ['prism_bracket', [0, -5.25, 1.35], [0.06, 0.06, 1.42], '0.55 0.55 0.55 1'],
    ]
    cfg = {'station_xyz_m': [-1.9, 5, 2.1], 'prism_offset_m': [0, -5.25, 2.15],
           'body_initial_xyz_m': [0, 30, 0.001], 'backsight_xyz_m': [-1.9, 1, 2.1],
           'station_yaw_rad': 0.35, 'angle_sigma_arcsec': 2, 'range_sigma_m': 0.001, 'range_ppm': 1.5,
           'static_interval_s': 4, 'prism_mount_sigma_m': 0.002,
           'parts': parts, 'mass_reference_kg': 79000,
           'assumptions': ['固定安装误差按每次独立安装三轴2mm高斯建模，仅作敏感性，不等同厂家对中精度概率定义',
                           '静态误差参考TS16标准棱镜模式；动态采用同量级理想瞬时观测，非TS16动态规格复现',
                           '安装坐标、简化部件、4米后视基线均为仿真设定，未实现设站标定',
                           '机身为运动学模型，79吨仅记录参考，不用于动力学验证']}
    (root / 'config/heading_reference.json').write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    sdf = ET.Element('sdf', version='1.6')
    w = add(sdf, 'world', name='heading_200m')
    physics = add(w, 'physics', name='default', type='ode')
    add(physics, 'max_step_size', '.002')
    add(physics, 'real_time_update_rate', '500')
    scene = add(w, 'scene')
    add(scene, 'ambient', '.65 .65 .65 1')
    add(scene, 'background', '.16 .18 .20 1')
    light = add(w, 'light', name='sun', type='directional')
    add(light, 'direction', '-.3 .1 -1')
    add(light, 'diffuse', '.8 .8 .8 1')
    # 复用v1同轴直段；移除综采设备和横向支巷，保留200米连续主巷。
    for i in range(10):
        inc = add(w, 'include')
        add(inc, 'uri', 'model://subt_tunnel_tile_5')
        add(inc, 'name', f'tunnel_{i:02d}')
        add(inc, 'pose', f'0 {10 + 20 * i} 0 0 0 0')
    m, link = model(w, 'ebz200h', [0, 30, 0.001])
    for name, xyz, size, color in parts:
        box(link, name, xyz, size, color)
    # 棱镜外壳为尺寸示意；其光学中心由配置给出，不作为遮挡自身的实体。
    prism_link = add(m, 'link', name='prism_optical_center')
    add(prism_link, 'pose', '0 -5.25 2.15 0 0 0')
    box(prism_link, 'grz122', [0, 0, 0], [.0925, .0925, .165], '1 .3 .05 1', False)
    joint = add(m, 'joint', name='prism_fixed_mount', type='fixed')
    add(joint, 'parent', 'base_link')
    add(joint, 'child', 'prism_optical_center')
    add(m, 'plugin', name='prism_truth', filename='libprism_truth.so')
    sensor = add(m, 'plugin', name='total_station_sensor', filename='libtotal_station_sensor.so')
    add(sensor, 'station', '-1.9 5 2.1')
    add(sensor, 'station_yaw', '0.35')
    add(sensor, 'acceptance', 'false')
    plugin = add(m, 'plugin', name='heading_motion', filename='libheading_experiment.so')
    add(plugin, 'experiment', 'false')
    truth = add(m, 'plugin', name='heading_truth', filename='libgazebo_ros_p3d.so')
    add(add(truth, 'ros'), 'remapping', 'odom:=/ground_truth')
    add(truth, 'body_name', 'base_link')
    add(truth, 'frame_name', 'world')
    add(truth, 'update_rate', '50')
    add(truth, 'gaussian_noise', '0')
    _, link = model(w, 'ts16_station', [-1.9, 5, 0])
    box(link, 'wall_mount', [0, 0, 0.975], [.08, .08, 1.95], '.5 .5 .5 1')
    box(link, 'instrument', [0, 0, 2.1], [.22, .22, .30], '.1 .6 .3 1', False)
    _, link = model(w, 'backsight', [-1.9, 1, 0])
    box(link, 'post', [0, 0, 1], [.06, .06, 2], '.5 .5 .5 1')
    box(link, 'gpr1', [0, 0, 2.1], [.08, .04, .08], '1 .3 .1 1', False)
    _, link = model(w, 'occlusion_panel', [10, 20, 1.2])
    box(link, 'panel', [0, 0, 0], [1, .2, 2.4], '.3 .3 .35 1')
    _, link = model(w, 'end_face', [0, 200.1, 1.75])
    box(link, 'rock', [0, 0, 0], [6, .2, 3.5], '.25 .22 .2 1')
    cam = add(add(w, 'gui'), 'camera', name='user_camera')
    add(cam, 'pose', '13 10 12 0 .4 2.1')
    ET.indent(sdf, space='  ')
    ET.ElementTree(sdf).write(root / 'worlds/heading_200m.sdf', encoding='unicode')
    print('已生成200米掘进定位场景和参考参数。')


if __name__ == '__main__':
    main()
