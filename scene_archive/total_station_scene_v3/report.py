"""独立回读实验数据并生成可追溯汇总图。"""
import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def audit(root):
    """从原始观测独立核对误差汇总；输入实验目录；返回审计结果。"""
    checks, rows_total = [], 0
    for summary_path in sorted(root.glob('*/seed_*/summary.json')):
        folder = summary_path.parent
        summary = json.loads(summary_path.read_text())
        cfg = json.loads((folder / 'config.json').read_text())
        with (folder / 'observations.csv').open() as stream:
            observations = list(csv.DictReader(stream))
        with (folder / 'truth.csv').open() as stream:
            truths = list(csv.DictReader(stream))
        errors = []
        assert len(observations) == len(truths) == summary['samples']
        for obs, truth in zip(observations, truths):
            rows_total += 1
            assert obs['sequence'] == truth['sequence']
            if obs['valid'] == 'False':
                assert obs['range_m'] == '' and obs['reason']
                continue
            # 从角距原始列独立计算二维位置，无调用原定位函数。
            r, a, e = [float(obs[key]) for key in ['range_m', 'azimuth_rad', 'elevation_rad']]
            a += cfg['station_yaw_rad'] + cfg['station_est_yaw_error_rad']
            xy = np.array([r * np.cos(e) * np.cos(a), r * np.cos(e) * np.sin(a)])
            xy += np.array(cfg['station_xyz_m'][:2]) + cfg['station_est_error_xyz_m'][:2]
            truth_xy = np.array([float(truth['prism_x']), float(truth['prism_y'])])
            errors.append(float(np.linalg.norm(xy - truth_xy)))
        assert len(errors) == summary['valid_samples']
        assert abs(float(np.sqrt(np.mean(np.square(errors)))) - summary['position_error_m']['rmse']) < 1e-10
        checks.append(summary['name'])
    return {'passed': bool(checks), 'runs': len(checks), 'observation_rows': rows_total,
            'basis': '原始角距独立重算位置RMSE、序号配对与无效观测空值检查'}


def export(fig, path):
    """导出单图与布局记录；输入图对象和无后缀路径；返回无。"""
    from audit_panel_alignment import require_matplotlib_panel_alignment
    fig.tight_layout()
    require_matplotlib_panel_alignment(fig, json_out=str(path) + '.alignment.json', strict=True)
    for extension in ['pdf', 'svg', 'png']:
        fig.savefig(str(path) + '.' + extension, dpi=220)
    plt.close(fig)


def plot_results(analytic, gazebo, output):
    """绘制独立种子统计图；输入两类结果目录和输出目录；保存图和图注，无返回值。"""
    output.mkdir(parents=True, exist_ok=True)
    data = json.loads((analytic / 'all_summaries.json').read_text())
    plt.rcParams.update({'font.size': 9, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
                         'axes.spines.top': False, 'axes.spines.right': False})
    # 图1展示距离变化对二维误差的影响，全部10个种子均纳入统计。
    fig, ax = plt.subplots(figsize=(6.3, 3.8))
    records = []
    for height, marker, color in [(0, 'o', '#346A9F'), (1, 's', '#A65C36')]:
        means, deviations = [], []
        for distance in [5, 10, 20, 40, 60]:
            values = [s['position_error_m']['rmse'] * 1000 for s in data
                      if s['name'] == f'static_d{distance}_h{height}']
            means.append(np.mean(values))
            deviations.append(np.std(values, ddof=1))
            records.extend([{'height_m': height, 'distance_m': distance, 'seed': i,
                             'position_rmse_mm': value} for i, value in enumerate(values)])
        ax.errorbar([5, 10, 20, 40, 60], means, yerr=deviations, marker=marker,
                    color=color, capsize=3, label=f'Height difference {height} m')
    ax.set(xlabel='Horizontal station-to-prism distance (m)', ylabel='2D position RMSE (mm)',
           ylim=(0, 3), title='Analytical static experiment')
    ax.legend(loc='lower right')
    export(fig, output / 'static_distance')
    with (output / 'static_source.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    # 图2为成对种子的延迟效应，纵轴是按接收时刻计算的误差。
    fig, ax = plt.subplots(figsize=(6.3, 3.8))
    base = sorted([s for s in data if s['name'] == 'dynamic_v0.1_offset0'], key=lambda s: s['seed'])
    delayed = sorted([s for s in data if s['name'] == 'latency_0.2s'], key=lambda s: s['seed'])
    for a, b in zip(base, delayed):
        values = [s['receive_time_position_error_m']['rmse'] * 1000 for s in [a, b]]
        ax.plot([0, 1], values, 'o-', color='#346A9F', alpha=.6, linewidth=.8, markersize=4)
    ax.set_xticks([0, 1], ['No latency', '200 ms latency'])
    ax.set(xlim=(-.4, 1.4), ylim=(0, 22), ylabel='Reception-time 2D RMSE (mm)',
           title='Paired random seeds: straight travel at 0.1 m/s')
    export(fig, output / 'latency_effect')
    # 图3所有Gazebo回放种子；不以仿真合成观测冒充真实仪器测量。
    physics = json.loads((gazebo / 'all_summaries.json').read_text())
    fig, ax = plt.subplots(figsize=(6.3, 3.8))
    ax.plot([s['seed'] for s in physics], [s['position_error_m']['rmse'] * 1000 for s in physics],
            'o-', color='#346A9F')
    ax.set(xlabel='Noise seed', ylabel='Sample-time 2D RMSE (mm)', ylim=(0, 3),
           title='Synthetic total-station observations on Gazebo trajectory')
    export(fig, output / 'gazebo_position')
    notes = '''图示用途：验证通用角距噪声模型与误差评价流程，不代表实际全站仪性能。
图1：每点为10次独立随机种子的RMSE均值，误差棒为种子间样本标准差；每次100帧，未排除数据。
图2：全部10个配对种子，线连接同一种子无延迟与200毫秒延迟的结果；包含起停段，无显著性检验。
图3：同一Gazebo原生轨迹上10次噪声实现，不是10次独立物理运行；纵轴为采样时刻配对误差。
所有参数均为研究假设：测距标准差2毫米、测角标准差2角秒、2Hz；无真实设备精度结论。
图形合同：单图定量比较，6.3×3.8英寸，9pt，PDF/SVG可编辑文字、PNG预览；全部原始数据保留。
'''
    (output / '图注与边界.txt').write_text(notes, encoding='utf-8')
    audits = {'analytic': audit(analytic), 'gazebo_replay': audit(gazebo)}
    (output / 'independent_audit.json').write_text(json.dumps(audits, ensure_ascii=False, indent=2))
    print(json.dumps(audits, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--analytic', type=Path, required=True)
    parser.add_argument('--gazebo', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--qa-dir', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.qa_dir))
    plot_results(args.analytic, args.gazebo, args.output)
