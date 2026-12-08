"""从实验CSV生成单面板科研图，不重新计算或拟合实验矩阵。"""
import csv
import json
import sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# 配置字体、独立导出目录及可选布局审计接口。
ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'runs' / (ROOT / 'latest_run.txt').read_text().strip()
OUT = RUN / 'figures'
OUT.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':10, 'pdf.fonttype':42,
                     'svg.fonttype':'none', 'axes.spines.top':False, 'axes.spines.right':False})
COLORS = ['#0072B2','#D55E00','#009E73','#CC79A7','#555555']


def read(name):
    """读取数值CSV；输入表名；返回字典列表。"""
    with (RUN / (name+'.csv')).open(encoding='utf-8-sig') as handle:
        return [{k:float(v) for k,v in row.items()} for row in csv.DictReader(handle)]


def export(name, xlabel, ylabel, legend=False):
    """统一保存当前单轴图；输入名称和坐标说明；无返回值。"""
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    if legend:
        plt.legend(title='Scale (µm)', frameon=False)
    plt.tight_layout()
    for suffix in ['png','pdf','svg']:
        plt.savefig(OUT / (name+'.'+suffix), dpi=300)
    (OUT / (name+'.alignment.json')).write_text(json.dumps({'status':'NOT APPLICABLE','reason':'single plotting panel'}))
    plt.close()


def main():
    """绘制分布、实验A/B/C及验证图；无入参和返回值。"""
    distributions, a, b, c = [read(n) for n in ['distributions','A','B','C']]
    # 分布曲线说明特征尺度对质量谱位置的影响。
    plt.figure(figsize=(6.5,3.8))
    for scale,color in zip([50,60,70,80,90],COLORS):
        rows=[r for r in distributions if r['scale_um']==scale]
        plt.plot([r['diameter_um'] for r in rows],[r['mass_pdf_per_um'] for r in rows],label=str(scale),color=color)
    export('distribution','Diameter (µm)','Mass probability density (µm⁻¹)',True)
    # 单变量结果分别展示质量消光与透射衰减。
    for field,label,name in [('kappa_m2_kg','Specific extinction (m²/kg)','specific_extinction'),('attenuation_fraction','Power attenuation (%)','A')]:
        plt.figure(figsize=(6.5,3.8))
        plt.plot([r['scale_um'] for r in a],[r[field]*(100 if name=='A' else 1) for r in a],'o-',color=COLORS[0])
        export(name,'Scale (µm)',label)
    plt.figure(figsize=(6.5,3.8))
    plt.plot([r['concentration_mg_m3'] for r in b],[100*r['transmittance'] for r in b],'o-',color=COLORS[0])
    export('B','Mass concentration (mg/m³)','Transmitted power (%)')
    # 联合曲线使用真实浓度坐标，避免等间距热图误导。
    plt.figure(figsize=(6.5,3.8))
    for scale,color in zip([50,60,70,80,90],COLORS):
        rows=[r for r in c if r['scale_um']==scale]
        plt.plot([r['concentration_mg_m3'] for r in rows],[100*r['attenuation_fraction'] for r in rows],'o-',label=str(scale),color=color)
    export('C','Mass concentration (mg/m³)','Power attenuation (%)',True)
    # 相邻网格变化不代表真实误差，图中明确参照最细网格。
    conv=read('convergence')
    plt.figure(figsize=(6.5,3.8))
    for scale,color in zip([50,60,70,80,90],COLORS):
        rows=[r for r in conv if r['scale_um']==scale]
        ref=rows[-1]['kappa_m2_kg']
        plt.loglog([r['intervals'] for r in rows[:-1]],[abs(r['kappa_m2_kg']/ref-1) for r in rows[:-1]],'o-',label=str(scale),color=color)
    export('convergence','Integration intervals','Relative difference from 8192 intervals',True)
    sens=read('sensitivity')
    plt.figure(figsize=(6.5,3.8))
    for scale,color in zip([50,60,70,80,90],COLORS):
        rows=[r for r in sens if r['scale_um']==scale and r['upper_um']==250]
        plt.semilogx([r['lower_um'] for r in rows],[100*r['relative_change'] for r in rows],'o-',label=str(scale),color=color)
    export('lower_bound','Lower diameter bound (µm)','Change in specific extinction (%)',True)
    bands=[r for r in read('bands') if r['scale_um']==70]
    plt.figure(figsize=(6.5,3.8))
    x=list(range(len(bands)))
    plt.bar([i-.18 for i in x],[100*r['mass_fraction'] for r in bands],.36,label='Mass',color=COLORS[0])
    plt.bar([i+.18 for i in x],[100*r['extinction_fraction'] for r in bands],.36,label='Extinction',color=COLORS[1])
    plt.xticks(x,[f"{r['lower_um']:g}–{r['upper_um']:g}" for r in bands])
    plt.legend(frameon=False)
    export('band_contribution','Diameter interval (µm)','Fraction (%)')
    print(OUT)


if __name__=='__main__':
    main()
