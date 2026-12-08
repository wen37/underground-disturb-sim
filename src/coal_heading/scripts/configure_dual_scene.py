#!/usr/bin/env python3
"""在增强版掘进场景上配置双棱镜及固定测站，重复运行不叠加部件。"""
import json
import math
import sys
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from build_heading import add, box, model
from enhance_visuals import visual


def part(link, name, xyz, size, color, collision=True):
    """添加盒体零件；输入链接、名称、坐标、尺寸及颜色；返回无。"""
    box(link, name, xyz, size, color, collision)


def cylinder(link, name, xyz, radius, length, color, rpy=(0, 0, 0), collision=True):
    """添加圆柱零件；输入链接、几何和颜色；返回无。"""
    pose = ' '.join(map(str, [*xyz, *rpy]))
    visual(link, name + '_visual', pose, 'cylinder', {'radius': radius, 'length': length}, color)
    if collision:
        c = add(link, 'collision', name=name + '_collision')
        add(c, 'pose', pose)
        g = add(add(c, 'geometry'), 'cylinder')
        add(g, 'radius', radius)
        add(g, 'length', length)


def fixed_link(machine, name, xyz):
    """创建与主机身固连的链接；输入模型、名称和局部坐标；返回链接。"""
    link = add(machine, 'link', name=name)
    add(link, 'pose', ' '.join(map(str, xyz)) + ' 0 0 0')
    joint = add(machine, 'joint', name=name + '_fixed', type='fixed')
    add(joint, 'parent', 'base_link')
    add(joint, 'child', name)
    return link


def prism(machine, name, xyz):
    """构建GRZ122简化分面外观；输入模型、链接名与光学中心；返回无。"""
    link = fixed_link(machine, name, xyz)
    # 外廓92.5毫米×165毫米；玻璃为光学目标，端点不作自身遮挡体。
    cylinder(link, 'grz122_glass', [0, 0, 0], .044, .107, '.55 .72 .78 1', collision=False)
    for z in [-.0675, .0675]:
        cylinder(link, 'grz122_cap_' + str(z), [0, 0, z], .04625, .03, '.13 .15 .16 1')
    for i in range(6):
        angle = i * math.pi / 3
        v = visual(link, 'reflector_' + str(i),
                   f'{.042*math.cos(angle)} {.042*math.sin(angle)} 0 0 0 {angle}',
                   'box', {'size': '.003 .039 .092'}, '.72 .86 .9 1')
        add(v.find('material'), 'specular', '.95 .95 .95 1')
    cylinder(link, 'leica_red_ring', [0, 0, -.047], .045, .006, '.75 .035 .04 1', collision=False)


def main():
    """更新默认世界和显示视角；无入参；返回无。"""
    root = Path(__file__).resolve().parents[1]
    # 用实际网格定位安装面，令平面安装板的最近边距为1毫米。
    sys.path.insert(0, str(root/'scenarios/coal_face_v1/tools'))
    from measure_clearance import collision_triangles, Rays
    models = root/'scenarios/coal_face_v1/models'
    local = collision_triangles(models/'subt_tunnel_tile_5', models)
    rays = Rays(np.concatenate([local+[0,10+20*i,0] for i in range(10)]))
    side_origins = [[0,y,z] for y in np.linspace(59.92,60.08,9) for z in np.linspace(1.75,1.95,9)]
    wall_x = -float(rays.cast(side_origins,[-1,0,0]).min())+.001
    roof_origins = [[x,y,1] for x in np.linspace(-.09,.09,9) for y in np.linspace(9.91,10.09,9)]
    roof_z = 1+float(rays.cast(roof_origins,[0,0,1]).min())-.001
    path = root / 'worlds/heading_200m.sdf'
    tree = ET.parse(path)
    w = tree.getroot().find('world')
    machine = w.find("model[@name='ebz200h']")
    machine.find('pose').text = '0 85 0.001 0 0 0'
    base = machine.find("link[@name='base_link']")
    # 移除旧单棱镜和本脚本上次生成的安装件。
    for child in list(machine):
        if child.tag in ['link', 'joint'] and child.get('name') != 'base_link':
            machine.remove(child)
    for child in list(base):
        if child.tag in ['visual', 'collision'] and child.get('name', '').startswith(('prism_bracket', 'sensor_rail', 'mount_', 'gud_')):
            base.remove(child)
    rear, front = [0, -2.8, 2.3], [0, -1.6, 2.8]
    silver, dark = '.55 .58 .61 1', '.12 .14 .16 1'
    # 主梁顶部共用刚性安装梁；前方2号棱镜比后方1号棱镜高0.5米，前后间距1.2米。
    part(base, 'sensor_rail', [0, -2.2, 2.06], [.24, 1.5, .05], silver)
    for label, point in [('rear', rear), ('front', front)]:
        top, bottom = point[2] - .0825, 2.085
        cylinder(base, 'mount_' + label, [0, point[1], (top + bottom) / 2], .018, top - bottom, silver)
        part(base, 'mount_' + label + '_foot', [0, point[1], 2.10], [.12, .12, .03], dark)
    prism(machine, 'prism_optical_center', rear)
    prism(machine, 'prism_front_optical_center', front)
    # 倾角仪位于两棱镜中间，与base_link直接固定，尺寸仅为外观假设。
    inclinometer = fixed_link(machine, 'gud90e_link', [0, -2.2, 2.12])
    part(inclinometer, 'gud90e_housing', [0, 0, 0], [.16, .12, .07], '.38 .42 .46 1')
    part(inclinometer, 'gud90e_label', [0, 0, .0355], [.10, .075, .001], '.92 .93 .9 1', False)
    cylinder(inclinometer, 'rs485_connector', [.095, 0, 0], .012, .03, dark, (0, math.pi/2, 0))
    # 固定设备重新生成，避免残留旧立柱和位置。
    for name in ['ts16_station', 'backsight']:
        old = w.find(f"model[@name='{name}']")
        if old is not None:
            w.remove(old)
    station, link = model(w, 'ts16_station', [-1.9, 60, 0])
    anchor_x = wall_x+1.9+.0175
    part(link, 'wall_anchor', [anchor_x, 0, 1.85], [.035, .16, .20], silver)
    left = anchor_x+.0175
    part(link, 'wall_shelf', [(left+.13)/2, 0, 1.94], [.13-left, .30, .04], silver)
    cylinder(link, 'tribrach', [0, 0, 1.985], .105, .05, dark)
    for x in [-.09, .09]:
        part(link, 'green_fork_' + str(x), [x, 0, 2.1], [.045, .17, .18], '.13 .48 .16 1')
    part(link, 'keypad', [0, -.08, 2.025], [.12, .025, .025], '.85 .86 .80 1')
    part(link, 'rear_display', [0, -.09, 2.045], [.105, .018, .045], '.08 .13 .17 1')
    part(link, 'leica_badge', [-.114, 0, 2.14], [.003, .045, .025], '.78 .025 .035 1', False)
    optical = add(station, 'link', name='station_optical_center')
    add(optical, 'pose', '0 0 2.1 0 0 0')
    cylinder(optical, 'telescope', [0, 0, 0], .05, .21, '.82 .84 .78 1', (math.pi/2, 0, 0), False)
    cylinder(optical, 'objective', [0, .108, 0], .038, .005, '.10 .24 .36 1', (math.pi/2, 0, 0), False)
    cylinder(optical, 'eyepiece', [0, -.115, 0], .023, .025, dark, (math.pi/2, 0, 0), False)
    joint = add(station, 'joint', name='station_optics_fixed', type='fixed')
    add(joint, 'parent', 'base_link')
    add(joint, 'child', 'station_optical_center')
    backsight, link = model(w, 'backsight', [0, 10, 0])
    # 吊挂板位于顶板内侧；几何校验会检查整个安装板是否穿墙。
    part(link, 'roof_plate', [0, 0, roof_z-.01], [.18, .18, .02], silver)
    cylinder(link, 'roof_hanger', [0, 0, (3.05+roof_z-.02)/2], .012, roof_z-.02-3.05, silver)
    optical = add(backsight, 'link', name='backsight_optical_center')
    add(optical, 'pose', '0 0 3.0 0 0 0')
    cylinder(optical, 'gph1_target', [0, 0, 0], .065, .025, '.85 .73 .15 1', (math.pi/2, 0, 0), False)
    cylinder(optical, 'gpr1_glass', [0, .014, 0], .032, .004, '.65 .80 .86 1', (math.pi/2, 0, 0), False)
    part(link, 'gph1_back', [0, -.025, 3.0], [.08, .015, .08], dark)
    joint = add(backsight, 'joint', name='backsight_fixed', type='fixed')
    add(joint, 'parent', 'base_link')
    add(joint, 'child', 'backsight_optical_center')
    # 同步更新运动和测量插件，不再使用旧位置。
    sensor = machine.find("plugin[@name='total_station_sensor']")
    sensor.find('station').text = '-1.9 60 2.1'
    # 独立读取第二棱镜链接真值，仅供验证，不进入机身解算。
    old_truth = machine.find("plugin[@name='prism_truth_2']")
    if old_truth is not None:
        machine.remove(old_truth)
    truth2 = add(machine, 'plugin', name='prism_truth_2', filename='libprism_truth.so')
    add(truth2, 'target_link', 'prism_front_optical_center')
    add(truth2, 'output_topic', '/prism2/truth')
    # 第二棱镜与第一棱镜在同一仿真时刻采样，各自执行角距和遮挡检测。
    old_sensor = machine.find("plugin[@name='total_station_sensor_2']")
    if old_sensor is not None:
        machine.remove(old_sensor)
    sensor2 = add(machine, 'plugin', name='total_station_sensor_2', filename='libtotal_station_sensor.so')
    for tag, value in [('target_link', 'prism_front_optical_center'),
                       ('output_topic', '/total_station/prism2/raw_observation'),
                       ('station', sensor.findtext('station')),
                       ('station_yaw', sensor.findtext('station_yaw')),
                       ('acceptance', sensor.findtext('acceptance', 'false')),
                       ('noise_enabled', sensor.findtext('noise_enabled', 'true'))]:
        add(sensor2, tag, value)
    motion = machine.find("plugin[@name='heading_motion']")
    for tag, value in [('initial_y', '85'), ('prism_offset', '0 -2.8 2.3'), ('station', '-1.9 60 2.1')]:
        n = motion.find(tag)
        if n is None:
            n = add(motion, tag)
        n.text = value
    cfg = json.loads((root / 'config/heading_reference.json').read_text())
    cfg.update(station_xyz_m=[-1.9, 60, 2.1], body_initial_xyz_m=[0, 85, .001],
               prism_offset_m=rear, prism_front_offset_m=front, inclinometer_offset_m=[0,-2.2,2.12],
               backsight_xyz_m=[0, 10, 3], travel_m=5, speed_m_s=.1)
    cfg['parts'] = [p for p in cfg['parts'] if p[0] != 'prism_bracket']
    cfg['assumptions'] = ['安装坐标为仿真设计；GRZ122外廓92.5毫米×165毫米；GUD90E外廓160×120×70毫米为未核实外观假设',
                          '倾角仪轴与机身轴平行；发布俯仰和横滚观测，默认无误差，可配置假设噪声；不提供航向',
                          '双棱镜分别发布同步角距，第二路位于/total_station/prism2；原GUI仍显示后棱镜',
                          '静态设备光学玻璃为射线终点，不作为自身遮挡体；支架和机身实体参与检查']
    (root / 'config/heading_reference.json').write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    route_path = root / 'config/heading_route.json'
    route = json.loads(route_path.read_text())
    route.update(start_xy_m=[0,85], end_xy_m=[0,105], prism_offset_m=rear)
    route_path.write_text(json.dumps(route, ensure_ascii=False, indent=2))
    views = {'overview': '1.75 76 2.8 0 .04 1.80', 'station': '-.5 58.3 2.45 0 .12 2.25',
             'prism': '1.3 80.5 3.15 0 .25 2.15', 'backsight': '1.2 12 2.9 0 -.05 -2.10'}
    for name, pose in views.items():
        w.find('gui/camera/pose').text = pose
        ET.indent(tree, space='  ')
        tree.write(root / f'worlds/heading_{name}.sdf', encoding='unicode')
    w.find('gui/camera/pose').text = views['overview']
    tree.write(path, encoding='unicode')
    (root / 'config/gui_views.json').write_text(json.dumps(views, indent=2))
    print('已生成双棱镜、倾角仪、侧壁测站与顶板后视目标。')


if __name__ == '__main__':
    main()
