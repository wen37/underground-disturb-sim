"""以真实Experiment.process验证无效输入、失效回波和三路消息适配。"""
import csv
import io
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from random import Random
from types import SimpleNamespace

# 从测试所在工程寻找运行代码，不依赖个人目录。
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run_heading import Experiment, dust_model
from geometry_msgs.msg import Pose
from sensor_msgs.msg import LaserScan


class Publisher:
    """收集实际发布消息的轻量替身。"""
    def __init__(self):
        """建立消息列表；无输入；返回无。"""
        self.messages=[]

    def publish(self,message):
        """保存消息；输入实际ROS消息；返回无。"""
        self.messages.append(message)


def main():
    """调用真实逐帧适配器；无输入；断言消息、CSV和诊断一致，返回无。"""
    # 中心束为有效5m，其他束覆盖NaN、无穷、零和超量程。
    scan=LaserScan();scan.header.stamp.sec=1;scan.range_min=.1;scan.range_max=10.
    scan.angle_min=-.03;scan.angle_increment=.01
    scan.ranges=[math.nan,math.inf,0.,5.,11.,2.,3.]
    pose=Pose();pose.position.y=10.;pose.orientation.w=1.
    output=io.StringIO();config=dust_model.load_config()
    node=SimpleNamespace(start=1.,args=SimpleNamespace(mode='static',concentration=20.),route={},
        cfg={'target':{'xyz_m':[0.,-5.,0.]},'station':{'xyz_m':[0.,0.,0.]},'sensors':{'lidar':{'xyz_m':[0.,0.,0.]}}},
        target_half_y=0.,frame_count=0,last_pose_sample=None,motion=[],frames=[],last_record=-1.,
        sem={'zones':[],'background_concentration_mg_m3':0.},bounds=[],model_cfg=config,rng=Random(42),
        research_valid=0,research_lost=0,valid_beams=0,invalid_beams=0,baseline_fail=0,mock_fail=0,
        sums=defaultdict(lambda:[0,0.,0.]),writer=csv.writer(output),rows=0)
    for name in ['pub_truth','pub_target','pub_mode','pub_base','pub_mock','pub_research','pub_diagnostic']:
        setattr(node,name,Publisher())
    # 控制研究分支产生无回波，保留真实baseline/mock调用以检验实际适配逻辑。
    original=dust_model.measure
    def forced_loss(**kwargs):
        """为研究分支注入无回波；输入生产调用关键字；返回真实Measurement结构。"""
        if kwargs['mode']=='research':
            return dust_model.Measurement(None,False,'RESEARCH_BELOW_THRESHOLD',.1,2.)
        return original(**kwargs)
    dust_model.measure=forced_loss
    try:Experiment.process(node,scan,1.,pose,0.,1.)
    finally:dust_model.measure=original
    base=node.pub_base.messages[0];mock=node.pub_mock.messages[0];research=node.pub_research.messages[0]
    diagnostic=json.loads(node.pub_diagnostic.messages[0].data);rows=list(csv.reader(io.StringIO(output.getvalue())))
    assert len(rows)==7 and node.invalid_beams==4 and node.research_lost==3
    assert diagnostic['raw_valid']=='0001011'
    assert diagnostic['observed_valid']=='0000000'
    assert diagnostic['state_codes']=='RRRTRTT'
    for index in [0,1,2,4]:
        raw=scan.ranges[index]
        for message in [base,mock,research]:
            value=message.ranges[index];assert (math.isnan(raw) and math.isnan(value)) or raw==value
        assert rows[index][9]=='False' and rows[index][26]=='' and rows[index][27]=='False'
        assert rows[index][28]=='RAW_NO_RETURN'
    for index in [3,5,6]:
        raw=scan.ranges[index]
        assert base.ranges[index]==raw and abs(mock.ranges[index]-raw-.02)<1e-6
        assert research.ranges[index]==math.inf
        assert rows[index][9]=='True' and rows[index][26]=='' and rows[index][27]=='False'
        assert rows[index][28]=='RESEARCH_BELOW_THRESHOLD'
    print(json.dumps({'passed':True,'raw_invalid':4,'forced_research_losses':3,'actual_process_called':True}))


if __name__=='__main__':main()
