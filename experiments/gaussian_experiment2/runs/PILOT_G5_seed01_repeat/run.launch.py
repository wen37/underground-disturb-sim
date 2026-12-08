"""Full-scale V0.2 scene with ideal raw sensors and independent Gazebo truth."""
from pathlib import Path
import os
import json
from ament_index_python.packages import get_package_share_directory, get_package_prefix
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    # 组装掘进场景启动项；无入参；返回LaunchDescription。
    share = Path(get_package_share_directory('coal_face_sim'))
    scene = share/'scenarios/coal_face_v1'
    reference = json.loads((share/'config/heading_reference.json').read_text())
    gazebo = Path(get_package_share_directory('gazebo_ros'))
    return LaunchDescription([
        DeclareLaunchArgument('dust_config', default_value=str(share/'dust/lidar_v2/model_config.json')),
        DeclareLaunchArgument('inclinometer_config', default_value=str(share/'config/inclinometer.yaml')),
        DeclareLaunchArgument('gui', default_value='true'),
        DeclareLaunchArgument('rviz', default_value='true'),
        SetEnvironmentVariable('GAZEBO_MODEL_PATH', str(scene/'models')),
        SetEnvironmentVariable('GAZEBO_PLUGIN_PATH', str(Path(get_package_prefix('coal_face_sim'))/'lib') + os.pathsep + os.environ.get('GAZEBO_PLUGIN_PATH', '')),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(str(gazebo/'launch/gazebo.launch.py')),
            launch_arguments={'world': '/home/ll/cave_eval_ws/experiments/gaussian_experiment2/runs/PILOT_G5_seed01_repeat/world.sdf',
                'pause': 'true', 'gui': LaunchConfiguration('gui'), 'params_file': str(share/'config/gazebo.yaml')}.items()),
        Node(package='coal_face_sim', executable='dust_observer.py', arguments=['--config', LaunchConfiguration('dust_config')], output='screen'),
        # 使用独立适配器实例处理第二棱镜，防止污染第一路观测和诊断。
        Node(package='coal_face_sim', executable='dust_observer.py', name='dust_observer_prism2',
            arguments=['--config', LaunchConfiguration('dust_config')],
            remappings=[('/total_station/raw_observation', '/total_station/prism2/raw_observation'),
                        ('/total_station/observation', '/total_station/prism2/observation'),
                        ('/dust/diagnostic', '/dust/prism2/diagnostic')], output='screen'),
        # 倾角仪传感器层读取真值生成观测，下游算法只消费观测。
        Node(package='coal_face_sim', executable='inclinometer.py',
            parameters=[LaunchConfiguration('inclinometer_config'), {'noise_enabled': False}], remappings=[('/inclinometer/observation', '/experiment/ideal/p2')], output='screen'),
        Node(package='coal_face_sim', executable='gaussian_observer.py', arguments=['--config', '/home/ll/cave_eval_ws/experiments/gaussian_experiment2/runs/PILOT_G5_seed01_repeat/noise.json'], output='screen'),
        # 联合定位仅消费双棱镜和倾角观测，输出base_link参考点。
        Node(package='coal_face_sim', executable='body_position_solver.py', output='screen'),
        Node(package='coal_face_sim', executable='station_solver.py', parameters=[{'station': reference['station_xyz_m'], 'station_yaw': reference['station_yaw_rad']}], output='screen'),
        Node(package='coal_face_sim', executable='route_monitor.py', arguments=['--config', str(share/'config/heading_route.json')], output='screen'),
        Node(package='coal_face_sim', executable='measurement_gui.py', arguments=['--world', '/home/ll/cave_eval_ws/experiments/gaussian_experiment2/runs/PILOT_G5_seed01_repeat/world.sdf'], output='screen', condition=IfCondition(LaunchConfiguration('gui'))),
        Node(package='rviz2', executable='rviz2', arguments=['-d', str(share/'config/heading_measurement.rviz')],
            parameters=[{'use_sim_time': True}], condition=IfCondition(LaunchConfiguration('rviz'))),
    ])
