"""联合验证真实路径积分与实际研究模型，期望来自分段手算。"""
import math
import sys
from pathlib import Path
from random import Random

# 生产模块从工程路径解析，测试不复制被测实现。
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from heading_math import path_concentration
from paths import DIST
sys.path.insert(0,str(DIST))
import dust_model


def main():
    """联合调用路径积分和研究模型；无输入；返回无，不符合独立解析期望时抛断言。"""
    zone={'zone_id':'high','polygon_xy_m':[[-1,1],[1,1],[1,5],[-1,5]],'z_min_m':0.,'z_max_m':2.,'respirable_concentration_mg_m3':20.}
    config=dust_model.load_config()
    # 5m路径中1m无尘、4m浓度20，浓度长度积80mg/m²、均值16mg/m³。
    for origin,end in [([0.,0.,1.],[0.,5.,1.]),([0.,5.,1.],[0.,0.,1.])]:
        data=path_concentration(origin,end,[zone],0.)
        assert abs(data['path_average_concentration_mg_m3']-16.)<1e-12
        assert abs(data['segments'][0]['length_m']-4.)<1e-12 and abs(data['background_length_m']-1.)<1e-12
        measured=dust_model.measure(raw_range_m=5.,concentration_mg_m3=data['path_average_concentration_mg_m3'],enabled=True,rng=Random(42),mode='research',config=config)
        tau=config.path_multiplier*config.extinction_per_mg_m3_m_inv*80.
        assert abs(measured.optical_depth-tau)<1e-12 and abs(measured.transmission-math.exp(-tau))<1e-12
        assert measured.valid==(math.exp(-tau)>=config.detection_ratio_threshold)
    # 背景1m浓度5，积分85，均值17；上侧边界按半开区间完全在背景中。
    background=path_concentration([0.,0.,1.],[0.,5.,1.],[zone],5.)
    assert abs(background['path_average_concentration_mg_m3']-17.)<1e-12
    boundary=path_concentration([1.,0.,1.],[1.,5.,1.],[zone],5.)
    assert boundary['path_average_concentration_mg_m3']==5. and boundary['segments']==[]
    # 仅从分区入口到出口的4m路径完全位于浓度20区域。
    inside=path_concentration([0.,1.,1.],[0.,5.,1.],[zone],0.)
    assert inside['path_average_concentration_mg_m3']==20.
    print({'passed':True,'mean_mg_m3':16.,'column_mg_m2':80.,'optical_depth':tau})


if __name__=='__main__':main()
