"""从实际运行级结果绘制浓度效应与动态响应，不合成实验数据。"""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from audit_panel_alignment import require_matplotlib_panel_alignment

# 报告图使用统一颜色、可编辑文字和物理单位。
plt.rcParams.update({'font.family': 'sans-serif', 'font.sans-serif': ['DejaVu Sans'], 'font.size': 8, 'axes.labelsize': 8,
                     'legend.fontsize': 7, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
                     'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.linewidth': .7, 'lines.linewidth': 1.2})
COLORS = ['#2166AC', '#B35806', '#6A51A3']


def save(fig, path):
    """检查面板对齐并导出；输入图对象及无扩展名路径；无返回值。"""
    fig.canvas.draw()
    require_matplotlib_panel_alignment(fig, json_out=str(path)+'.alignment.json', strict=True)
    fig.savefig(str(path)+'.png', dpi=300)
    fig.savefig(str(path)+'.pdf')
    fig.savefig(str(path)+'.svg')
    plt.close(fig)


def decorate(axes):
    """添加面板标识和轻网格；输入坐标轴序列；无返回值。"""
    for i, ax in enumerate(np.asarray(axes).flat):
        ax.annotate(chr(97+i), xy=(0, 1), xycoords='axes fraction', xytext=(-28, 9),
                    textcoords='offset points', fontweight='bold', fontsize=9)
        ax.grid(axis='y', alpha=.18)


def curve(ax, frame, metric, label, color, style):
    """绘制运行级均值与样本标准差；输入轴、表、列及样式；无返回值。"""
    stats = frame.groupby('concentration')[metric].agg(['mean', 'std', 'count'])
    spread = stats['std'].to_numpy() if (stats['count'] > 1).all() else None
    ax.errorbar(stats.index, stats['mean'], yerr=spread, label=label, color=color,
                linestyle=style, marker='o', markersize=3, capsize=2)


def main():
    """生成阶段图像；输入输出目录与阶段；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=['pilot', 'formal'], required=True)
    args = parser.parse_args()
    tables = args.output / 'results' / (args.stage+'_summary')
    out = args.output / 'figures' / args.stage
    out.mkdir(parents=True, exist_ok=True)
    ranges = pd.read_csv(tables / 'range_metrics_per_run.csv')
    positions = pd.read_csv(tables / 'position_metrics_per_run.csv')
    ranges = ranges[ranges.run_id.str.contains('B_')]
    positions = positions[positions.run_id.str.contains('B_')]
    # 浓度→两路测距：均值呈现方向，RMSE呈现误差幅度。
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.4))
    fig.subplots_adjust(left=.12, right=.97, bottom=.12, top=.84, wspace=.35, hspace=.48)
    for i in range(2):
        for j, metric in enumerate(['mean_error_mm', 'rmse_mm']):
            ax = axes[i, j]
            for noise, style in [(False, '--'), (True, '-')]:
                frame = ranges[(ranges.prism == i+1) & (ranges.noise == noise)]
                curve(ax, frame, metric, 'Noisy' if noise else 'Noise-free', COLORS[int(noise)], style)
            ax.set(xlabel='Dust concentration (mg/m³)', ylabel=('Mean error' if j == 0 else 'Range RMSE')+' (mm)',
                   title=f'Prism {i+1}')
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper center', ncol=2, frameon=False)
    fig.text(.5, .91, 'Error bars: ±1 SD across runs; absent for a single run', ha='center', fontsize=7)
    decorate(axes)
    save(fig, out / 'fig1_concentration_range')
    # 测距误差向机身位置传播：总误差及三个路线轴分量。
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.4))
    fig.subplots_adjust(left=.12, right=.97, bottom=.12, top=.84, wspace=.35, hspace=.48)
    for ax, axis in zip(axes.flat, ['3d', 'lateral', 'longitudinal', 'vertical']):
        for noise, style in [(False, '--'), (True, '-')]:
            curve(ax, positions[positions.noise == noise], 'rmse_'+axis+'_mm',
                  'Noisy' if noise else 'Noise-free', COLORS[int(noise)], style)
        ax.set(xlabel='Dust concentration (mg/m³)', ylabel='Position RMSE (mm)', title=axis.capitalize())
    fig.legend(handles, labels, loc='upper center', ncol=2, frameon=False)
    fig.text(.5, .91, 'Error bars: ±1 SD across runs; absent for a single run', ha='center', fontsize=7)
    decorate(axes)
    save(fig, out / 'fig2_concentration_position')
    # 配对差值补充：RMSE差值不是独立粉尘误差分量。
    paired = pd.read_csv(tables / 'paired_baseline_comparison.csv')
    paired = paired[paired.run_id.str.contains('B_') & (paired.kind == 'position')]
    paired = paired.merge(positions[['run_id', 'noise', 'concentration']], on='run_id', validate='one_to_one')
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    fig.subplots_adjust(left=.12, right=.97, bottom=.18, top=.83)
    for noise, style in [(False, '--'), (True, '-')]:
        curve(ax, paired[paired.noise == noise], 'delta_rmse_mm', 'Noisy' if noise else 'Noise-free', COLORS[int(noise)], style)
    ax.set(xlabel='Dust concentration (mg/m³)', ylabel='Paired RMSE increment (mm)')
    ax.legend(loc='upper left', frameon=False)
    fig.text(.5, .94, 'Same-seed baseline comparison; bars: ±1 run SD', ha='center', fontsize=8)
    save(fig, out / 'fig2b_paired_increment')
    # 动态响应：预先指定种子0代表性轨迹，完整重复统计另存表格。
    prefix = 'pilot_' if args.stage == 'pilot' else ''
    for noise in [False, True]:
        run = args.output / 'results' / f'{prefix}D_n{int(noise)}_s0'
        if not (run / 'paired_observations.csv').exists():
            continue
        obs = pd.read_csv(run / 'paired_observations.csv')
        pos = pd.read_csv(run / 'position_errors.csv')
        fig, axes = plt.subplots(5, 1, figsize=(7.2, 9.6), sharex=True)
        fig.subplots_adjust(left=.14, right=.97, bottom=.07, top=.94, hspace=.32)
        p1 = obs[obs.prism == 1]
        axes[0].step(p1.sim_time_s, p1.concentration_mg_m3, where='post', color='#444444')
        axes[0].set_ylabel('Dust (mg/m³)')
        for prism in [1, 2]:
            frame = obs[obs.prism == prism]
            for ax, metric in zip(axes[1:3], ['injected_bias_m', 'range_error_m']):
                ax.plot(frame.sim_time_s, frame[metric]*1000, color=COLORS[prism-1], label=f'Prism {prism}')
        axes[1].set_ylabel('Injected bias (mm)')
        axes[2].set_ylabel('Range error (mm)')
        axes[1].legend(loc='lower left', bbox_to_anchor=(0, 1.01), frameon=False, ncol=2, borderaxespad=0)
        axes[3].plot(pos.sim_time_s, pos.e_3d_m*1000, color=COLORS[0])
        axes[3].set_ylabel('3D error (mm)')
        for axis, color in zip(['lateral', 'longitudinal', 'vertical'], COLORS):
            axes[4].plot(pos.sim_time_s, pos['e_'+axis+'_m']*1000, color=color, label=axis.capitalize())
        axes[4].set(xlabel='Relative simulation time (s)', ylabel='Axis error (mm)')
        axes[4].legend(loc='lower left', bbox_to_anchor=(0, 1.01), ncol=3, frameon=False, borderaxespad=0)
        for ax in axes:
            for t in [20, 40, 60, 80, 100]:
                ax.axvline(t, color='#999999', linewidth=.5, linestyle=':')
            ax.set_xlim(0, 120)
        fig.suptitle('Dynamic dust: '+('Noisy, seed 0' if noise else 'Noise-free'), fontsize=10)
        decorate(axes)
        save(fig, out / f'fig3_dynamic_n{int(noise)}')
    # 距离图只展示已执行的模型输入测试，不当作现场距离律。
    distance_file = args.output / 'results/experiment_c/distance_sensitivity.csv'
    if distance_file.exists() and args.stage == 'formal':
        distance = pd.read_csv(distance_file)
        fig, ax = plt.subplots(figsize=(7.2, 3.4))
        fig.subplots_adjust(left=.12, right=.97, bottom=.18, top=.85)
        for i, (concentration, group) in enumerate(distance.groupby('concentration_mg_m3')):
            group = group.sort_values('distance_m')
            ax.plot(group.distance_m, group.bias_m*1000, marker='o', color=COLORS[i], label=f'{concentration} mg/m³')
        ax.set(xlabel='Optical path length (m)', ylabel='Model bias (mm)')
        ax.legend(loc='upper right', frameon=False)
        fig.text(.5, .94, 'Sensitivity of the assumed linear distance scaling', ha='center', fontsize=8)
        save(fig, out / 'fig4_distance_sensitivity')
    (out / 'figure_contract.md').write_text('''# 图像契约与统计口径

Python/Matplotlib；定量面板；PNG 300 DPI、PDF可编辑文字，统一宽度7.2英寸，字体不低于7pt。
图1回答浓度如何改变两路测距方向和幅度；图2回答如何传播为机身三维及路线轴误差；图2b以配对基线排除不同噪声实现的影响；图3按浓度→注入→测距→定位→分轴误差展示动态传递。
所有曲线来自真实实验CSV，不填补未完成工况。无噪声每浓度1次；有噪声正式实验每浓度10个独立种子，误差棒为运行级样本标准差，非帧级标准差，非置信区间。试运行只有一个种子时不绘制SD。
动态展示预先指定的种子0，不将单轨迹视为跨种子均值。无显著性检验。不得把RMSE差值解释为独立粉尘误差分量。英文标签用于保证字体可移植。
''')
    print('Figures written', out, flush=True)


if __name__ == '__main__':
    main()
