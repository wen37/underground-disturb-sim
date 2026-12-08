"""从同一结果表生成设计表与数值模拟图。"""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np


def setup():
    """选择可用中文字体；无入参；返回无。"""
    local = Path(__file__).resolve().parents[1]/'assets/chinese_font.ttc'
    fonts = font_manager.findSystemFonts()
    candidates = [p for p in fonts if 'NotoSansCJK' in p or 'wqy' in p.lower()]
    if local.exists():
        candidates.insert(0, str(local))
    if candidates:
        font_manager.fontManager.addfont(candidates[0])
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=candidates[0]).get_name()
    plt.rcParams['axes.unicode_minus'] = False


def save(fig, path):
    """保存并关闭图片；输入画布和路径；返回无。"""
    fig.tight_layout()
    fig.savefig(path, dpi=180, bbox_inches='tight')
    plt.close(fig)


def design(rows, output):
    """绘制分类实验矩阵；输入48行和目录；返回无。"""
    setup()
    groups = list(dict.fromkeys(r['diameter_id'] for r in rows))
    concentrations = list(dict.fromkeys(r['concentration_mg_m3'] for r in rows))
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.axis('off')
    cells = [[r['case_id'] for r in rows if r['diameter_id'] == g] for g in groups]
    labels = [f"{g}: {next(r['diameter_um'] for r in rows if r['diameter_id']==g):g} μm" for g in groups]
    table = ax.table(cellText=cells, rowLabels=labels, colLabels=[f'{c:g} mg/m³' for c in concentrations], loc='center', cellLoc='center')
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1, 1.8)
    ax.set_title('数值模拟实验设计：直径 × 质量浓度（分类坐标）', pad=25)
    save(fig, output / 'experiment_matrix.png')


def results(rows, output, test_mode):
    """绘制五类结果图；输入CSV重读结果、目录、测试标志；返回无。"""
    setup()
    output.mkdir(parents=True, exist_ok=True)
    title = '数值模拟 · 合成参数测试' if test_mode else '数值模拟 · 模型计算数据'
    a = [r for r in rows if r['concentration_id'] == 'C3']
    b = [r for r in rows if r['diameter_id'] == 'D1']
    for name, subset, key, xlabel in [('A', a, 'diameter_um', '颗粒直径（μm）'), ('B', b, 'concentration_mg_m3', '质量浓度（mg/m³）')]:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.plot([r[key] for r in subset], [r['transmittance'] for r in subset], 'o-')
        ax.set(xlabel=xlabel, ylabel='功率比 T=P/P0', title=f'{title} / 实验{name}')
        ax.grid(alpha=.25)
        save(fig, output / f'experiment_{name}.png')
    for field, name, ylabel in [('transmittance', 'experiment_C', '功率比 T=P/P0'), ('extinction_coefficient_m1', 'extinction', '消光系数 β（1/m）')]:
        fig, ax = plt.subplots(figsize=(9, 6))
        for group in dict.fromkeys(r['diameter_id'] for r in rows):
            selected = [r for r in rows if r['diameter_id'] == group]
            ax.plot([r['concentration_mg_m3'] for r in selected], [r[field] for r in selected], 'o-', label=f"{group}: {selected[0]['diameter_um']:g} μm")
        ax.set(xlabel='质量浓度（mg/m³）', ylabel=ylabel, title=title)
        ax.legend(ncol=2)
        ax.grid(alpha=.25)
        save(fig, output / f'{name}.png')
    fig, ax = plt.subplots(figsize=(9, 6))
    values = np.array([r['transmittance'] for r in rows]).reshape(8, 6)
    im = ax.imshow(values, vmin=0, vmax=1, aspect='auto', cmap='viridis')
    ax.set_xticks(range(6), [f"{r['concentration_mg_m3']:g}" for r in b])
    ax.set_yticks(range(8), [f"{r['diameter_um']:g}" for r in a])
    ax.set(xlabel='质量浓度（mg/m³，分类坐标）', ylabel='直径（μm，分类坐标）', title=title)
    fig.colorbar(im, ax=ax, label='功率比 T=P/P0')
    save(fig, output / 'heatmap.png')
