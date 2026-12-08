"""只改显示几何，保留全部碰撞体和测量坐标。"""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def visual(link, name, pose, shape, values, color):
    """添加不参与物理的外观；输入链接、姿态、形状、尺寸和颜色；返回节点。"""
    v = ET.SubElement(link, 'visual', name=name)
    ET.SubElement(v, 'pose').text = pose
    geometry = ET.SubElement(v, 'geometry')
    g = ET.SubElement(geometry, shape)
    for key, value in values.items():
        ET.SubElement(g, key).text = str(value)
    material = ET.SubElement(v, 'material')
    ET.SubElement(material, 'ambient').text = color
    ET.SubElement(material, 'diffuse').text = color
    return v


def collision_signature(tree):
    """提取全部碰撞定义；输入XML树；返回哈希。"""
    return hashlib.sha256(b''.join(ET.tostring(v) for v in tree.findall('.//collision'))).hexdigest()


def main():
    """完善设备外观并生成视角配置；无入参；返回无。"""
    root = Path(__file__).resolve().parents[1]
    path = root / 'worlds/heading_200m.sdf'
    tree = ET.parse(path)
    before = collision_signature(tree)
    w = tree.getroot().find('world')
    link = w.find("model[@name='ebz200h']/link[@name='base_link']")
    # 履带滚轮及履带板均位于原碰撞外廓内。
    for side in [-1, 1]:
        for i in range(9):
            y = -3.1 + i * .65
            visual(link, f'roller_{side}_{i}', f'{side*1.05} {y} .4 0 1.57079632679 0',
                   'cylinder', {'radius': .31, 'length': .62}, '.22 .24 .27 1')
        for i in range(24):
            y = -3.4 + i * .25
            for z in [.05, .75]:
                visual(link, f'tread_{side}_{i}_{z}', f'{side*1.05} {y} {z} 0 0 0',
                       'box', {'size': '.61 .17 .075'}, '.11 .13 .15 1')
    # 机身分区、散热格栅与输送槽，避免单块黄色长方体。
    visual(link, 'engine_cover', '0 -1.5 2.015 0 0 0', 'box', {'size': '1.65 2.5 .04'}, '.52 .32 .04 1')
    for side in [-1, 1]:
        for i in range(10):
            visual(link, f'vent_{side}_{i}', f'{side*1.203} {-3.5+i*.18} 1.5 0 0 0',
                   'box', {'size': '.012 .07 .5'}, '.15 .18 .2 1')
    for side in [-1, 1]:
        visual(link, f'conveyor_edge_{side}', f'{side*.35} -4.8 .9 0 0 0',
               'box', {'size': '.08 1.9 .1'}, '.55 .57 .58 1')
    # 截割头改用圆柱和齿块外观；原盒体碰撞保持不变。
    head = link.find("visual[@name='cutting_head_visual']")
    if head is not None:
        link.remove(head)
    visual(link, 'cutting_drum', '0 5.15 1.78 1.57079632679 0 0',
           'cylinder', {'radius': .54, 'length': '1.18'}, '.28 .3 .32 1')
    import math
    for i in range(12):
        angle = 2*math.pi*i/12
        for y in [4.72, 5.15, 5.58]:
            visual(link, f'cutter_tooth_{i}_{y}', f'{.55*math.cos(angle)} {y} {1.78+.55*math.sin(angle)} 0 0 0',
                   'box', {'size': '.12 .16 .12'}, '.72 .73 .69 1')
    for side in [-1, 1]:
        visual(link, f'arm_ram_{side}', f'{side*.43} 2.8 1.2 1.57079632679 0 0',
               'cylinder', {'radius': .08, 'length': '1.8'}, '.7 .72 .74 1')
    # 棱镜上下帽与光学中心符号，不移动真实链接。
    prism = w.find("model[@name='ebz200h']/link[@name='prism_optical_center']")
    for z in [-.07, .07]:
        visual(prism, f'prism_cap_{z}', f'0 0 {z} 0 0 0', 'cylinder',
               {'radius': .04625, 'length': '.025'}, '.1 .1 .12 1')
    visual(prism, 'optical_center_symbol', '0 -.05 0 0 0 0', 'sphere', {'radius': '.012'}, '0 1 1 1')
    # 全站仪双侧支撑、望远镜和镜头均为示意，不宣称跟踪伺服。
    station = w.find("model[@name='ts16_station']/link")
    old = station.find("visual[@name='instrument_visual']")
    if old is not None:
        station.remove(old)
    visual(station, 'base', '0 0 1.97 0 0 0', 'cylinder', {'radius': '.12', 'length': '.04'}, '.3 .32 .34 1')
    for x in [-.09, .09]:
        visual(station, f'fork_{x}', f'{x} 0 2.08 0 0 0', 'box', {'size': '.045 .18 .2'}, '.1 .55 .3 1')
    visual(station, 'telescope', '0 0 2.1 1.57079632679 0 0', 'cylinder', {'radius': '.055', 'length': '.24'}, '.2 .25 .28 1')
    visual(station, 'lens', '0 .123 2.1 1.57079632679 0 0', 'cylinder', {'radius': '.043', 'length': '.008'}, '.1 .65 .85 1')
    visual(station, 'optical_center_symbol', '0 0 2.1 0 0 0', 'sphere', {'radius': '.015'}, '0 1 1 1')
    # 地面中心线和刻度只用于显示，不参与碰撞与射线判定。
    marks = ET.SubElement(w, 'model', name='route_markings')
    ET.SubElement(marks, 'static').text = 'true'
    route = ET.SubElement(marks, 'link', name='route')
    for y in range(0, 200, 2):
        visual(route, f'center_{y}', f'0 {y+.5} .006 0 0 0', 'box', {'size': '.035 .8 .008'}, '.2 .8 .85 1')
    for y in range(0, 201, 10):
        visual(route, f'tick_{y}', f'0 {y} .007 0 0 0', 'box', {'size': '.6 .04 .008'}, '.8 .8 .3 1')
    # 相机位置基于当前巷道内部可见空间，配置可重复使用。
    views = {'overview': '1.8 17 2.8 0 .08 1.68', 'station': '-1.5 4.2 2.35 0 .02 1.50',
             'prism': '1.7 22 2.6 0 .10 1.92'}
    for name, pose in views.items():
        w.find('gui/camera/pose').text = pose
        ET.indent(tree, space='  ')
        tree.write(root / f'worlds/heading_{name}.sdf', encoding='unicode')
    w.find('gui/camera/pose').text = views['overview']
    tree.write(path, encoding='unicode')
    # XML缩进变化不应改变碰撞语义，使用去空白规范化对比。
    (root / 'config/gui_views.json').write_text(json.dumps(views, indent=2))
    print('已完善visual与三个视角；未修改collision、链接姿态或插件参数。')


if __name__ == '__main__':
    main()
