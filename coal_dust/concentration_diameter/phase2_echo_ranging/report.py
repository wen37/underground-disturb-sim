"""从已保存统计表生成中文结果说明及科学图表，不重新生成观测。"""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parent


def read_rows(path):
    """读取统计CSV并转换数值；输入路径；返回字典列表。"""
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        for key, value in row.items():
            try:
                row[key] = float(value)
            except (ValueError, TypeError):
                pass
    return rows


def finish(fig, directory, name):
    """保存单面板图及几何记录；输入画布、目录和名称；返回无。"""
    fig.tight_layout()
    fig.canvas.draw()
    geometry = [list(ax.get_window_extent().bounds) for ax in fig.axes]
    (directory/f'{name}.alignment.json').write_text(json.dumps({'status':'NOT APPLICABLE', 'reason':'单数据面板；颜色条为辅助轴', 'axes_pixels':geometry}))
    fig.savefig(directory/f'{name}.png', dpi=300)
    fig.savefig(directory/f'{name}.pdf')
    fig.savefig(directory/f'{name}.svg')
    plt.close(fig)


def heatmap(values, cfg, directory, name, title, label, vmin=None, vmax=None):
    """绘制分类热图；输入矩阵、标签及范围；返回无。"""
    fig, ax = plt.subplots(figsize=(7.2,5))
    im = ax.imshow(values, aspect='auto', cmap='viridis', vmin=vmin, vmax=vmax)
    ax.set_xticks(range(6), cfg['concentrations_mg_m3'])
    ax.set_yticks(range(8), cfg['diameters_um'])
    ax.set_xlabel('质量浓度 (mg/m³；分类坐标)')
    ax.set_ylabel('颗粒直径 (μm；分类坐标)')
    ax.set_title('合成参数数值模拟\n'+title)
    fig.colorbar(im, ax=ax, label=label)
    finish(fig, directory, name)


def generate(run_path):
    """从运行数据生成独立报告目录；输入运行路径；返回报告路径。"""
    cfg = json.loads((run_path/'config_snapshot/experiment.json').read_text())
    summary = read_rows(run_path/'summary.csv')
    effects = read_rows(run_path/'improvement.csv')
    target = run_path/'reports'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:6])
    target.mkdir(parents=True)
    font_path = ROOT.parent/'assets/chinese_font.ttc'
    font_manager.fontManager.addfont(str(font_path))
    plt.rcParams.update({'font.family':'sans-serif',
                         'font.sans-serif':[font_manager.FontProperties(fname=str(font_path)).get_name(), 'DejaVu Sans'],
                         'font.size':10, 'pdf.fonttype':42, 'svg.fonttype':'none', 'axes.unicode_minus':False})
    fixed = [r for r in summary if r['experiment']=='2B' and r['method']=='SINGLE']
    matrix = np.array([[next(r['echo_ratio_mean'] for r in fixed if r['diameter_um']==d and r['concentration_mg_m3']==c and r['distance_m']==10) for c in cfg['concentrations_mg_m3']] for d in cfg['diameters_um']])
    heatmap(matrix*100, cfg, target, 'echo_ratio', '往返回波功率比', '回波功率比 (%)')
    with (target/'echo_ratio_percent.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['diameter_um']+cfg['concentrations_mg_m3'])
        writer.writerows([[d,*values] for d,values in zip(cfg['diameters_um'],matrix*100)])
    # 各距离分面分别输出，共用颜色范围，避免过密的多面板标签。
    limits = (min(r['rmse_mm'] for r in fixed),max(r['rmse_mm'] for r in fixed))
    for distance in cfg['distances_m']:
        values = [[next(r['rmse_mm'] for r in fixed if r['diameter_um']==d and r['concentration_mg_m3']==c and r['distance_m']==distance) for c in cfg['concentrations_mg_m3']] for d in cfg['diameters_um']]
        heatmap(values, cfg, target, f'rmse_R{distance}', f'单次测距RMSE：距离{distance} m', 'RMSE (mm)', *limits)
    fig, ax = plt.subplots(figsize=(7.2,5))
    for distance in cfg['distances_m']:
        # 零浓度共享基准仅显示一次，其余40组均保留。
        group = {r['source_id']:r for r in fixed if r['distance_m']==distance}.values()
        ax.scatter([r['echo_ratio_mean'] for r in group], [r['std_mm'] for r in group], s=12, alpha=.6, label=f'{distance} m')
    x = np.linspace(matrix.min(),1,100)
    ax.plot(x, cfg['sigma_distance0_m']*1000/x, color='black', label='高信噪比理论')
    ax.set(xlabel='往返回波比', ylabel='单次测距STD (mm)', title='合成参数数值模拟\n回波强度与测距离散程度')
    ax.legend(loc='upper center', bbox_to_anchor=(.5,-.16), ncol=3, frameon=False)
    finish(fig,target,'echo_std')
    # 按距离和序列完整展示算法比较与配对区间，不合并不同工况。
    for distance in cfg['distances_m']:
        for sequence in ['S1','S2']:
            fig, ax = plt.subplots(figsize=(7.2,4.8))
            for method, color, marker in [('M1','#666666','o'),('M2','#0072B2','s'),('M3','#D55E00','x')]:
                rows = sorted([r for r in summary if r['experiment']=='2C' and r['distance_m']==distance and r['sequence_id']==sequence and r['method']==method], key=lambda r:r['diameter_um'])
                ax.plot([r['diameter_um'] for r in rows], [r['rmse_mm'] for r in rows], marker=marker, color=color, label=method, linewidth=1)
            ax.set(xlabel='颗粒直径 (μm)', ylabel='批次估计RMSE (mm)', title=f'合成参数数值模拟\n{distance} m，{sequence}：30次观测算法比较')
            ax.legend(loc='upper center', bbox_to_anchor=(.5,-.16), ncol=3, frameon=False)
            finish(fig,target,f'methods_R{distance}_{sequence}')
        fig, ax = plt.subplots(figsize=(7.2,5))
        for sequence, color, marker in [('S1','#666666','o'),('S2','#0072B2','s')]:
            rows = sorted([r for r in effects if r['distance_m']==distance and r['sequence_id']==sequence], key=lambda r:r['diameter_um'])
            x = np.array([r['diameter_um'] for r in rows])
            y = np.array([r['eta_percent'] for r in rows])
            # 区间端点直接画线，避免百分位区间不包含点估计时产生负误差棒。
            ax.vlines(x, [r['ci_low'] for r in rows], [r['ci_high'] for r in rows], color=color)
            ax.scatter(x,y,color=color,marker=marker,label=sequence)
        ax.axhline(0,color='#aaaaaa',linewidth=.8)
        ax.set(xlabel='颗粒直径 (μm)', ylabel='RMSE改善率 (%)', title=f'合成参数数值模拟\n{distance} m：配对bootstrap 95%区间')
        ax.legend(loc='upper center', bbox_to_anchor=(.5,-.16), ncol=2, frameon=False)
        finish(fig,target,f'improvement_R{distance}')
    lines = ['# 阶段2主要结果', '', '全部为合成参数模型计算数据。M1普通平均，M2观测强度加权，M3真实方差理想参照。', '',
             f"每配置{cfg['batches']}个独立批次，每批30次。STD使用ddof=1，误差定义为估计值减真值。", '',
             '## 无尘基准', '', '| 距离/m | 单次STD/mm | 30次平均RMSE/mm |', '|---|---:|---:|']
    for d in cfg['distances_m']:
        single = next(r for r in summary if r['experiment']=='2A' and r['distance_m']==d and r['method']=='SINGLE')
        mean = next(r for r in summary if r['experiment']=='2A' and r['distance_m']==d and r['method']=='M1')
        lines.append(f"| {d} | {single['std_mm']:.6f} | {mean['rmse_mm']:.6f} |")
    lines += ['', '## 全部自适应比较', '', '| 距离/m | 粒径/μm | 序列 | M1 RMSE/mm | M2 RMSE/mm | M3 RMSE/mm | 改善率/% | 95%区间/% |', '|---|---:|---|---:|---:|---:|---:|---|']
    for effect in effects:
        vals = {r['method']:r['rmse_mm'] for r in summary if r['condition_id']==effect['condition_id']}
        lines.append(f"| {effect['distance_m']:g} | {effect['diameter_um']:g} | {effect['sequence_id']} | {vals['M1']:.6f} | {vals['M2']:.6f} | {vals['M3']:.6f} | {effect['eta_percent']:.6f} | [{effect['ci_low']:.6f}, {effect['ci_high']:.6f}] |")
    mixed = [r for r in effects if r['sequence_id']=='S2']
    lines += ['', '## 结果解释', '',
              f"本次混合浓度40个配置的改善率范围为{min(r['eta_percent'] for r in mixed):.6f}%至{max(r['eta_percent'] for r in mixed):.6f}%；其中{sum(r['ci_low']>0 for r in mixed)}个配置的逐配置95%区间完全高于0。此计数不是经过多重比较校正的总体显著性结论。", '',
              '恒定序列的理想加权与普通平均一致；观测权重含噪声，实际差异见表。混合序列中的改善不能外推为单次系统偏差被消除。', '',
              '各距离无尘回波幅度相同，跨距离差异主要是模拟波动，不代表真实距离损耗规律。回波降低造成的是本模型下的随机离散增大，不能断言每个随机RMSE点严格单调。', '',
              '各配置分别统计，没有将共享零浓度行视为独立重复。图中RMSE为批次样本的点估计，改善率区间使用相同批次配对重采样；未剔除大误差或负改善率。', '',
              '参数仍需真实材料与仪器标定：波长、颗粒密度、n/k、调制频率、接收噪声、无尘回波随距离关系。当前设置不表示真实煤尘或仪器性能。']
    (target/'主要结果.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(f'报告：{target}', flush=True)
    return target
