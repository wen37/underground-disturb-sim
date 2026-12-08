"""核对显式标准差配置与本轮默认模型数值一致。"""
import importlib.util
import json
from pathlib import Path
import sys


def module(name,path):
    """加载独立模块；输入名称与路径；返回模块。"""
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def main():
    """逐帧验证兼容性和独立参数；输入已安装节点路径与报告路径；返回无。"""
    old=module('installed_noise',Path(sys.argv[1]))
    new=module('configurable_noise',Path(__file__).with_name('gaussian_observer.py'))
    cfg={'seed':1,'range':True,'angle':True,'tilt':True,'multiplier':1.0}
    explicit=dict(cfg,range_sigma_m=.001,range_ppm=1.5,azimuth_sigma_arcsec=2.0,
                  elevation_sigma_arcsec=2.0,pitch_sigma_deg=.02,roll_sigma_deg=.02)
    for k in range(1,601):
        for kind in range(3):
            obs={'stamp_ns':k*100000000,'valid':True,'range_m':25+k*.01,'azimuth_rad':1.2,'elevation_rad':.03,
                 'pitch_rad':0.,'roll_rad':0.}
            assert old.inject(obs,kind,cfg)==new.inject(obs,kind,explicit)
    # 改一个通道的标准差，其他通道的抽样和输出必须保持不变。
    original,diag=new.inject(obs,0,explicit)
    changed,diag2=new.inject(obs,0,dict(explicit,azimuth_sigma_arcsec=4.0))
    assert original['range_m']==changed['range_m'] and original['elevation_rad']==changed['elevation_rad']
    assert diag2['channels'][1]['error']==2*diag['channels'][1]['error']
    output=Path(sys.argv[2])
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({'passed':True,'comparison_cases':1800,'explicit_defaults_equal_original':True,
                                  'independent_sigma_scaling':True,'reference_config':explicit},indent=2))
    print('CONFIGURATION_COMPATIBILITY_PASS 1800')


if __name__=='__main__':
    main()
