"""只读检查当前 Mock 接口与论文参数边界，不替换业务模型。"""
import importlib.util
import json
import math
from pathlib import Path
from random import Random
import sys

def main():
    """功能：执行接口和参数检查；入参：命令行模型路径；返回：结果字典。"""
    # 从指定文件加载当前模型，避免误用历史副本。
    model_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / 'dust_model.py'
    spec = importlib.util.spec_from_file_location('audited_dust', model_path)
    model = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = model
    spec.loader.exec_module(model)
    checks = []
    for distance in [0.1, 5., 7., 30.]:
        for concentration in [0., 1., 100., 1000.]:
            for enabled in [False, True]:
                result = model.measure(raw_range_m=distance, concentration_mg_m3=concentration, enabled=enabled, rng=Random(42))
                expected = distance + (0.02 if enabled else 0)
                checks.append(abs(result.observed_range_m-expected)<1e-12 and result.valid)
    # 非法距离和浓度必须被拒绝。
    rejected = []
    for field, values in [('raw_range_m', [0., -1., math.nan, math.inf]), ('concentration_mg_m3', [-1., math.nan, math.inf])]:
        for value in values:
            args = dict(raw_range_m=5., concentration_mg_m3=100., enabled=True, rng=Random(42))
            args[field] = value
            try:
                model.measure(**args)
                rejected.append(False)
            except ValueError:
                rejected.append(True)
    # 按论文表3、表4的原始数值计算，不做裁剪或重新标定。
    groups = ['<20','20-45','45-60','60-90','90-125','125-150','150-180','212-250']
    a0 = [.0061,.0445,0.,-.0088,-.0002,.0246,.0303,.0237]
    a1 = [9.4846,10.7,19.2,25.2,34.3,36.8,44.4,216.6]
    b0 = [1.00001,.99998,1.,.99998,1.00002,1.00001,.99999,.99998]
    b1 = [4.0844,7.811,6.2578,9.9547,3.631,-92.7828,37.077,268.202]
    b2 = [.02889,.02517,.06795,.10753,.20799,21.8649,.03921,-1.3084]
    rows=[]
    for i,group in enumerate(groups):
        k=a0[i]+a1[i]*1e-4*100
        cutoff=-math.log(.062)/k
        rows.append(dict(group_um=group,k_at_100=k,cutoff_path_m_at_100=cutoff,threshold_residual=abs(math.exp(-k*cutoff)-.062),zero_concentration_index=b0[i],negative_k_below_mg_m3=max(0.,-a0[i]/(a1[i]*1e-4)),index_derivative_at_zero=b1[i]*1e-7,turning_concentration=-b1[i]/(2*b2[i])))
    # 该输出是公式自洽性核算，不是对作者数据的重拟合。
    concentration_outputs = [model.measure(raw_range_m=5., concentration_mg_m3=c, enabled=True, rng=Random(42)).observed_range_m for c in [0.,1.,100.,1000.]]
    return dict(mock_cases=len(checks),mock_passed=all(checks),invalid_cases=len(rejected),invalid_rejected=all(rejected),model_name=model.MODEL_NAME,model_version=model.MODEL_VERSION,concentration_changes_output=len(set(concentration_outputs))>1,paper_threshold_ratio=6.65/107.25,paper_parameters=rows)

if __name__ == '__main__':
    print(json.dumps(main(),ensure_ascii=False,indent=2))
