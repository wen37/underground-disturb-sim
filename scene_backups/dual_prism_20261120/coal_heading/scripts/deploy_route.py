"""原位部署路线监测功能。"""
from pathlib import Path
import json
import shutil

# 源码直接写入现有工程，归档保持不变。
root = Path(__file__).resolve().parents[1]
config = {'start_xy_m': [0.0, 30.0], 'end_xy_m': [0.0, 50.0], 'limit_m': .05,
          'prism_offset_m': [0.0, -5.25, 2.15], 'body_yaw_rad': 0.0, 'timeout_s': 1.0,
          'note': '50mm为功能测试阈值，不是合作方或工业允许偏差；仅适用固定已知姿态'}
(root/'config/heading_route.json').write_text(json.dumps(config, ensure_ascii=False, indent=2))
p = root/'CMakeLists.txt'
s = p.read_text()
if 'scripts/route_monitor.py' not in s:
    s = s.replace('ament_package()', 'install(PROGRAMS scripts/route_monitor.py DESTINATION lib/${PROJECT_NAME})\n\nament_package()')
p.write_text(s)
p = root/'launch/heading.launch.py'
s = p.read_text()
if "executable='route_monitor.py'" not in s:
    s = s.replace("Node(package='coal_face_sim', executable='station_solver.py', output='screen'),", "Node(package='coal_face_sim', executable='station_solver.py', output='screen'),\n        Node(package='coal_face_sim', executable='route_monitor.py', arguments=['--config', str(share/'config/heading_route.json')], output='screen'),")
p.write_text(s)
