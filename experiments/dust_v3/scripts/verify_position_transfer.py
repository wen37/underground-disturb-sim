"""独立检查无噪声双棱镜径向缩放向机身位置的传播。"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from evaluate_results import load_run


def main():
    """比较几何预测与真实节点输出；输入交付目录；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    ws = Path(__file__).resolve().parents[3]
    reference = json.loads((ws / 'src/coal_heading/config/heading_reference.json').read_text())
    station = np.asarray(reference['station_xyz_m'])
    rows = []
    for c in [0, 100, 300, 500, 800, 1000, 1500]:
        path = args.output / 'results' / f'B_n0_c{c}_s0'
        meta, data = load_run(path)
        assert meta['status'] == 'captured' and not meta['range']
        for ns, est in sorted(data['/body/estimate'].items()):
            if not est['valid']:
                raise ValueError('无噪声传播检验出现无效定位')
            points = [np.array([data[topic][ns]['point'][k] for k in 'xyz']) for topic in ['/prism/truth', '/prism2/truth']]
            body = data['/ground_truth'][ns]['pose']['pose']['position']
            body_position = np.array([body[k] for k in 'xyz'])
            bias = data['/total_station/observation'][ns]['dust']['bias_m']
            factor = bias / np.linalg.norm(points[0]-station)
            prediction = factor*((points[0]+points[1])/2-station)
            actual = np.asarray(est['position'])-body_position
            residual = np.linalg.norm(actual-prediction)
            rows.append(dict(run_id=path.name, concentration=c, stamp_ns=ns, residual_m=residual,
                             predicted_x_m=prediction[0], predicted_y_m=prediction[1], predicted_z_m=prediction[2],
                             actual_x_m=actual[0], actual_y_m=actual[1], actual_z_m=actual[2]))
    frame = pd.DataFrame(rows)
    (args.output / 'results/transfer_check').mkdir(exist_ok=True)
    frame.to_csv(args.output / 'results/transfer_check/position_transfer_residuals.csv', index=False)
    maximum = float(frame.residual_m.max())
    result = dict(samples=len(frame), max_residual_m=maximum, passed=maximum <= 1e-10,
                  formula='e_body = (bias_1 / true_range_1) * (mean(true_prism_1, true_prism_2) - station)',
                  scope='无噪声、两路相同比例缩放；独立真值仅用于事后分析，不输入定位器')
    (args.output / 'reports/position_transfer_check.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))
    assert result['passed']


if __name__ == '__main__':
    main()
