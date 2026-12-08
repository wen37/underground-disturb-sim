"""联合定位验收：独立姿态构造、失效及真实Gazebo全程比对。"""
import importlib.util
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time
import numpy as np
import rclpy
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from ament_index_python.packages import get_package_prefix, get_package_share_directory


def load(name, path):
    """加载待测安装模块；输入名称与路径；返回模块。"""
    spec = importlib.util.spec_from_file_location(name,path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def observation(point, target, cfg):
    """独立生成理想角距；输入世界点、目标及标定；返回观测。"""
    x,y,z = point-np.array(cfg['station_xyz_m'])
    return {'stamp_ns':1000000000,'frame_id':'station','units':'m,rad','target_id':target,
            'valid':True,'reason':'','range_m':float(np.linalg.norm([x,y,z])),
            'azimuth_rad':math.atan2(y,x)-cfg['station_yaw_rad'],
            'elevation_rad':math.atan2(z,math.hypot(x,y))}


def numeric_checks(module, cfg):
    """独立Rodrigues构造姿态并检验杆臂换算；输入模块和配置；返回摘要。"""
    rng = np.random.default_rng(2314)
    residuals = []
    for index in range(100):
        # 使用轴角公式构造旋转，避免复用被测函数生成预期值。
        axis = rng.normal(size=3)
        axis /= np.linalg.norm(axis)
        angle = rng.uniform(-.8,.8)
        x,y,z = axis
        skew = np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
        matrix = np.eye(3)+math.sin(angle)*skew+(1-math.cos(angle))*(skew@skew)
        position = rng.uniform([-2,80,0],[2,95,1])
        rear = observation(position+matrix@cfg['prism_offset_m'],'prism_optical_center',cfg)
        front = observation(position+matrix@cfg['prism_front_offset_m'],'prism_front_optical_center',cfg)
        ux,uy,uz = matrix[2]
        tilt = {'stamp_ns':1000000000,'frame_id':'gud90e_link','body_frame_id':'base_link',
                'units':'rad','valid':True,'pitch_rad':math.atan2(uy,math.hypot(ux,uz)),
                'roll_rad':math.atan2(-ux,uz)}
        result = module.solve(rear,front,tilt,cfg)
        assert result['valid'], result
        error = float(np.linalg.norm(np.array(result['position'])-position))
        residuals.append(error)
        assert error<1e-10, result
    # 检查倾角误差确实传递到位置，而非偷偷沿用真值或固定姿态。
    changed = dict(tilt,pitch_rad=tilt['pitch_rad']+.01)
    perturbed = module.solve(rear,front,changed,cfg)
    assert np.linalg.norm(np.array(perturbed['position'])-position)>.001
    assert not module.solve(rear,dict(front,valid=False,reason='OCCLUDED'),tilt,cfg)['valid']
    assert not module.solve(rear,dict(front,stamp_ns=2),tilt,cfg)['valid']
    assert not module.solve(rear,dict(front,target_id='wrong'),tilt,cfg)['valid']
    assert not module.solve(rear,front,dict(tilt,valid=False,reason='OUT_OF_UPRIGHT_RANGE'),cfg)['valid']
    return {'rotation_cases':100,'max_position_error_m':max(residuals),'invalid_and_noise_propagation':'passed'}


def main():
    """启动隔离场景并逐时刻对比真值；无入参；返回无。"""
    prefix = Path(get_package_prefix('coal_face_sim'))
    share = Path(get_package_share_directory('coal_face_sim'))
    module = load('body_solver',prefix/'lib/coal_face_sim/body_position_solver.py')
    cfg = json.loads((share/'config/heading_reference.json').read_text())
    report = numeric_checks(module,cfg)
    out = Path(__file__).parent/'body_position_validation'
    out.mkdir(exist_ok=True)
    rclpy.init()
    node = rclpy.create_node('body_position_validation')
    estimates, truths = {}, {}

    def estimate(msg):
        """采集机身估计；输入JSON消息；返回无。"""
        row = json.loads(msg.data)
        estimates[row['stamp_ns']] = row

    def truth(msg):
        """采集独立机身真值供验收；输入Odometry；返回无。"""
        ns = msg.header.stamp.sec*1000000000+msg.header.stamp.nanosec
        p = msg.pose.pose.position
        truths[ns] = [p.x,p.y,p.z]

    node.create_subscription(String,'/body/estimate',estimate,1000)
    node.create_subscription(Odometry,'/ground_truth',truth,1000)
    env = os.environ.copy()
    env.update(GAZEBO_MASTER_URI='http://127.0.0.1:11378',GAZEBO_MODEL_DATABASE_URI='')
    with (out/'launch.log').open('w') as log:
        process = subprocess.Popen(['ros2','launch','coal_face_sim','heading.launch.py','gui:=false','rviz:=false'],env=env,stdout=log,stderr=log,start_new_session=True)
        try:
            deadline = time.monotonic()+150
            while time.monotonic()<deadline:
                rclpy.spin_once(node,timeout_sec=.02)
                if estimates and max(estimates)>=56000000000:
                    break
                assert process.poll() is None, '启动提前退出'
            assert estimates and max(estimates)>=56000000000, '未采到全程输出'
            graph = node.get_subscriber_names_and_types_by_node('body_position_solver','/')
            assert not any(topic in ['/ground_truth','/prism/truth','/prism2/truth'] for topic,_ in graph), graph
            valid = [row for row in estimates.values() if row['valid'] and row['stamp_ns'] in truths]
            assert len(valid)>500, len(valid)
            errors = [float(np.linalg.norm(np.array(row['position'])-truths[row['stamp_ns']])) for row in valid]
            assert max(errors)<1e-8, max(errors)
            assert any(row['stamp_ns']<5000000000 for row in valid)
            assert any(row['stamp_ns']>55000000000 for row in valid)
            report.update(passed=True,matched_samples=len(valid),max_gazebo_error_m=max(errors),
                          rmse_m=float(np.sqrt(np.mean(np.square(errors)))),
                          first=valid[0],last=valid[-1],subscriptions=graph)
        finally:
            os.killpg(process.pid,signal.SIGINT)
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGTERM)
                process.wait(timeout=8)
            node.destroy_node()
            rclpy.shutdown()
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    (out/'observations.json').write_text(json.dumps(estimates,ensure_ascii=False))
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
