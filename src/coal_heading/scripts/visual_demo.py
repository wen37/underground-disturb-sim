#!/usr/bin/env python3
"""一键启动Gazebo、RViz、测量面板并执行可复现六工况演示。"""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import time
import xml.etree.ElementTree as ET


def main():
    """启动并收尾本次演示；输入视角、输出目录、时长与录像开关；返回无。"""
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--view',choices=['overview','station','prism'],default='overview')
    parser.add_argument('--duration',type=float,default=104);parser.add_argument('--record',action='store_true')
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    root=Path(__file__).resolve().parents[1]
    tree=ET.parse(root/f'worlds/heading_{args.view}.sdf')
    for name in ['heading_motion','total_station_sensor']:
        plugin=tree.find(f".//plugin[@name='{name}']");v=plugin.find('acceptance')
        if v is None:v=ET.SubElement(plugin,'acceptance')
        v.text='true'
    tree.write(out/'demo.sdf',encoding='unicode')
    env=os.environ.copy();env.update(ROS_DOMAIN_ID='161',GAZEBO_MASTER_URI='http://127.0.0.1:11361',GAZEBO_MODEL_DATABASE_URI='',
        GAZEBO_MODEL_PATH=str(root/'scenarios/coal_face_v1/models'),
        GAZEBO_PLUGIN_PATH=str(root.parents[1]/'install/coal_face_sim/lib')+':'+env.get('GAZEBO_PLUGIN_PATH',''))
    processes=[]
    with (out/'runtime.log').open('w') as log:
        try:
            # 先启动订阅者，降低启动阶段漏帧；每个子进程使用独立进程组。
            commands=[['python3',str(root/'scripts/station_solver.py')],
                      ['python3',str(root/'scripts/measurement_gui.py'),'--world',str(out/'demo.sdf'),'--output',str(out),'--stop-at',str(args.duration)]+(['--record'] if args.record else []),
                      ['rviz2','-d',str(root/'config/heading_measurement.rviz'),'--ros-args','-p','use_sim_time:=true']]
            commands.append(['python3',str(root/'scripts/dust_observer.py')])
            for command in commands:processes.append(subprocess.Popen(command,env=env,stdout=log,stderr=log,start_new_session=True))
            time.sleep(2)
            processes.append(subprocess.Popen(['gzserver',str(out/'demo.sdf'),'-s','libgazebo_ros_init.so','-s','libgazebo_ros_factory.so'],env=env,stdout=log,stderr=log,start_new_session=True))
            time.sleep(2)
            processes.append(subprocess.Popen(['gzclient'],env=env,stdout=log,stderr=log,start_new_session=True))
            deadline=time.monotonic()+args.duration*4+90
            while time.monotonic()<deadline and processes[1].poll() is None:
                if processes[0].poll() is not None or processes[4].poll() is not None:raise RuntimeError('测量或仿真进程意外退出')
                time.sleep(.5)
            print(f'GUI进程退出码：{processes[1].poll()}；结果目录：{out}',flush=True)
        finally:
            for p in reversed(processes):
                if p.poll() is None:
                    os.killpg(p.pid,signal.SIGINT)
                    try:p.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=8)


if __name__=='__main__':main()
