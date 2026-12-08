"""在正式数据确定的实际距离范围内分析既有距离缩放假设。"""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd


def main():
    """执行距离敏感性计算；输入交付目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert json.loads((args.output / 'reports/formal_gate.json').read_text())['passed'], '核心正式实验尚未通过'
    ws = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(ws / 'lidar_dist/lidar_v3'))
    from dust_model import DustAdapter
    source = args.output / 'results/B_n0_c0_s0/paired_observations.csv'
    observed = pd.read_csv(source)
    distances = np.sort(observed.loc[observed.prism == 1, 'true_range_m'].unique())
    choices = [('calibration', 8.149), ('scene_near', distances[0]),
               ('scene_middle', distances[len(distances)//2]), ('scene_far', distances[-1])]
    out = args.output / 'results/experiment_c'
    out.mkdir(exist_ok=True)
    rows = []
    for c in [500, 1000]:
        cfg = dict(enabled=True, concentration_mode='fixed', concentration_mg_m3=c,
                   policy=dict(allow_range_scaling=True, allow_device_transfer=True))
        (out / f'concentration_{c}.json').write_text(json.dumps(cfg, indent=2))
        adapter = DustAdapter(cfg)
        calibration = None
        for label, distance in choices:
            raw = dict(stamp_ns=0, frame_id='station', target_id='prism_optical_center', units='m,rad',
                       valid=True, noise=False, reason='', hit='', range_m=float(distance), ideal_range_m=float(distance),
                       azimuth_rad=0, elevation_rad=0)
            obs, diag = adapter.measure(raw)
            assert obs['valid']
            # 每个距离工况保存完整调用输入与输出，区分模型测试和Gazebo运行。
            case_config = dict(dust=cfg, raw_input=raw, method='independent model input', noise=False,
                               seed=None, duration_s=None, distance_source=label)
            (out / f'config_c{c}_{label}.json').write_text(json.dumps(case_config, ensure_ascii=False, indent=2))
            (out / f'output_c{c}_{label}.json').write_text(json.dumps(dict(observation=obs, diagnostic=diag), ensure_ascii=False, indent=2))
            if label == 'calibration':
                calibration = diag['bias_m']
            rows.append(dict(concentration_mg_m3=c, case=label, distance_m=distance, bias_m=diag['bias_m'],
                             calibration_bias_m=calibration, predicted_ratio=distance/8.149,
                             observed_ratio=diag['bias_m']/calibration,
                             scaling_residual_m=diag['bias_m']-calibration*distance/8.149,
                             method='independent model input; scene distances from recorded Gazebo raw',
                             flags=';'.join(diag['flags'])))
    frame = pd.DataFrame(rows)
    frame.to_csv(out / 'distance_sensitivity.csv', index=False)
    frame[['concentration_mg_m3', 'case', 'distance_m', 'predicted_ratio', 'observed_ratio', 'scaling_residual_m']].to_csv(out / 'distance_scaling_comparison.csv', index=False)
    pairs = observed[observed.prism == 1].merge(observed[observed.prism == 2], on='stamp_ns', suffixes=('_rear', '_front'))
    pairs[['stamp_ns', 'true_range_m_rear', 'true_range_m_front']].to_csv(out / 'actual_dual_prism_distances.csv', index=False)
    (args.output / 'reports/experiment_c_report.md').write_text('# 实验C：距离缩放敏感性\n\n'
        + '采用独立模型输入检查8.149 m及真实场景已到达的近、中、远斜距，不移动或破坏原场景。近中远分别从后棱镜真实距离的最小值、去重距离序列中点和最大值选取，避免停止段重复样本使中距等于远距。\n\n'
        + '\n'.join(f'- {label}: {distance:.9f} m' for label, distance in choices)
        + f"\n\n8组计算完成。最大缩放残差{frame.scaling_residual_m.abs().max():.3g} m。比例来自v3既定线性假设，不能称为真实激光测距距离规律的物理验证。两路实际距离与偏差差值见独立CSV及正式汇总。\n")
    print('C complete', choices)


if __name__ == '__main__':
    main()
