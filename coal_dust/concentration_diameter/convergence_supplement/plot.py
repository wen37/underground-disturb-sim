"""从保存的实际CSV重绘图表，避免图例遮挡曲线。"""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    """读取结果并导出两张图；无入参；不修改计算数据。"""
    root=Path(__file__).resolve().parent
    out=root/'runs'/(root/'latest_run.txt').read_text().strip()
    with (out/'results.csv').open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    # 图例在图外，保留全部尺度和网格。
    plt.rcParams.update({'font.size':10,'pdf.fonttype':42,'svg.fonttype':'none'})
    for key,name,label in [('beta_m1','beta','Extinction coefficient (m⁻¹)'),('relative_change_percent','relative_change','Adjacent-grid relative change (%)')]:
        fig,ax=plt.subplots(figsize=(6.4,3.7))
        for scale in [50,60,70,80,90]:
            selected=[r for r in rows if int(r['scale_um'])==scale and r[key]!='']
            ax.plot([int(r['intervals']) for r in selected],[float(r[key]) for r in selected],'o-',label=str(scale))
        levels=sorted({int(r['intervals']) for r in rows})
        ax.set_xscale('log',base=2)
        ax.set_xticks(levels,labels=list(map(str,levels)))
        ax.set_xlabel('Number of intervals' if name=='beta' else 'Number of intervals in finer grid')
        ax.set_ylabel(label)
        if name=='relative_change':
            ax.set_yscale('log')
            ax.axhline(.1,color='black',linestyle='--',label='0.1% criterion')
        ax.legend(title='Scale (µm)',fontsize=8,frameon=False,loc='center left',bbox_to_anchor=(1,0.5))
        fig.tight_layout()
        for ext in ['png','pdf','svg']:
            fig.savefig(out/(name+'.'+ext),dpi=300)
        plt.close(fig)


if __name__=='__main__':
    main()
