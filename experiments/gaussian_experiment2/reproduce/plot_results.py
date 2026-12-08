"""用真实实验数据生成误差时序、分组比较、分布和敏感性图。"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'deps'))
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager


def main():
    """绘制并导出图件；输入数据根目录和对齐检查工具目录；返回无。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--audit-dir',type=Path,required=True)
    parser.add_argument('--time-series-only',action='store_true')
    args=parser.parse_args()
    sys.path.insert(0,str(args.audit_dir))
    from audit_panel_alignment import require_matplotlib_panel_alignment
    root=args.root
    out=root/'图表'
    out.mkdir(exist_ok=True)
    qa=root/'qa'
    qa.mkdir(exist_ok=True)
    font_manager.fontManager.addfont('C:/Windows/Fonts/msyh.ttc')
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Microsoft YaHei','DejaVu Sans'],
                         'font.size':10,'pdf.fonttype':42,'svg.fonttype':'none','axes.unicode_minus':False,
                         'axes.spines.top':False,'axes.spines.right':False})
    summary={} if args.time_series_only else json.loads((root/'analysis.json').read_text())['summary']
    colors=['#4477AA','#EE7733','#228833','#CC6677','#AA3377','#333333']

    def save(fig,name):
        """检查布局并输出图件；输入画布与文件名；返回无。"""
        fig.canvas.draw()
        require_matplotlib_panel_alignment(fig,json_out=str(qa/(name+'.alignment.json')),strict=True)
        fig.savefig(out/(name+'.pdf'))
        fig.savefig(out/(name+'.svg'))
        fig.savefig(out/(name+'.png'),dpi=300)
        plt.close(fig)

    # 同一预先指定种子展示时间变化；无噪声图保留真实数值量级。
    for g in ['G0','G1','G2','G3','G4','G5']:
        seed=0 if g=='G0' else 1
        a=np.load(root/'runs'/f'{g}_seed{seed:02d}'/'arrays.npz')
        fig,axes=plt.subplots(3,1,figsize=(9,8),sharex=True)
        fig.subplots_adjust(left=.14,right=.96,bottom=.10,top=.90,hspace=.25)
        fig.suptitle(f'{g} 各轴位置误差（估计值减真值；种子 {seed}）',y=.96,fontsize=13)
        for i,ax in enumerate(axes):
            ax.axhline(0,color='#999999',ls='--',lw=.8,label='零参考线')
            ax.plot(a['time'],a['error'][:,i]*1000,color=colors[i],lw=.8,label=f'Δ{"XYZ"[i]}')
            ax.axvline(5,color='#BBBBBB',ls=':',lw=.8)
            ax.axvline(55,color='#BBBBBB',ls=':',lw=.8)
            ax.set_ylabel(f'Δ{"XYZ"[i]} (mm)')
            ax.set_xlim(0,60)
            ax.legend(loc='lower right',bbox_to_anchor=(1,1.01),ncol=2,fontsize=8,frameon=False)
        axes[-1].set_xlabel('仿真时间 (s)')
        save(fig,'01_误差时序_'+g)
    if args.time_series_only:
        return
    # 各组运行级均值与95%t置信区间。
    groups=['G0','G1','G2','G3','G4','G5']
    fig,ax=plt.subplots(figsize=(9,5.4))
    fig.subplots_adjust(left=.12,right=.96,bottom=.20,top=.84)
    for shift,key,label,color in [(-.08,'rmse_x_mm','横向 RMSE','#4477AA'),(.08,'rmse3d_mm','三维 RMSE','#EE7733')]:
        mean=np.array([summary[g][key]['mean'] for g in groups])
        half=np.array([summary[g][key]['high']-summary[g][key]['mean'] for g in groups])
        ax.errorbar(np.arange(6)+shift,mean,yerr=half,fmt='o',capsize=4,color=color,label=label)
    ax.set_xticks(np.arange(6),groups)
    ax.set_ylabel('运动段 RMSE (mm)')
    ax.set_xlabel('实验组别')
    ax.set_ylim(bottom=0)
    ax.legend(loc='upper left',ncol=2)
    fig.suptitle('仪器噪声对机身定位精度的影响',y=.95,fontsize=13)
    fig.text(.5,.035,'G1–G5：30次运行均值及95% t置信区间；G0：单次无噪声基线',ha='center',fontsize=9)
    save(fig,'02_分组精度比较')
    # 每种子500帧且权重相同，累计分布是描述性样本分布，不作为独立重复。
    fig,ax=plt.subplots(figsize=(9,5.4))
    fig.subplots_adjust(left=.12,right=.96,bottom=.20,top=.87)
    for g,color in zip(groups[1:],colors):
        values=[]
        for seed in range(1,31):
            a=np.load(root/'runs'/f'{g}_seed{seed:02d}'/'arrays.npz')
            mask=(a['time']>=5)&(a['time']<55)
            values.extend(np.linalg.norm(a['error'][mask],axis=1)*1000)
        x=np.sort(values)
        ax.plot(x,np.arange(1,len(x)+1)/len(x),label=g,color=color,lw=1.5)
        ax.plot(np.quantile(x,.95),.95,'o',color=color,ms=4)
    ax.axhline(.95,color='#888888',ls='--',lw=.8)
    ax.set_xlabel('三维位置误差 (mm)')
    ax.set_ylabel('累计概率')
    ax.set_ylim(0,1.02)
    ax.set_xlim(left=0)
    ax.legend(loc='lower right',ncol=2)
    fig.suptitle('运动段三维位置误差分布',y=.95,fontsize=13)
    fig.text(.5,.035,'每组30种子×500帧等权合并；圆点为合并样本P95，非运行级P95均值',ha='center',fontsize=9)
    save(fig,'03_误差累计分布')
    fig,ax=plt.subplots(figsize=(9,5.4))
    fig.subplots_adjust(left=.12,right=.96,bottom=.20,top=.87)
    for key,label,color in [('rmse_x_mm','横向 RMSE','#4477AA'),('rmse3d_mm','三维 RMSE','#EE7733')]:
        selected=[summary[g][key] for g in ['G5_half','G5','G5_double']]
        ax.errorbar([.5,1,2],[r['mean'] for r in selected],yerr=[r['high']-r['mean'] for r in selected],fmt='o-',capsize=4,color=color,label=label)
    ax.set_xticks([.5,1,2])
    ax.set_xlabel('噪声标准差倍率')
    ax.set_ylabel('运动段 RMSE (mm)')
    ax.set_ylim(bottom=0)
    ax.legend()
    fig.suptitle('联合噪声强度敏感性',y=.95,fontsize=13)
    fig.text(.5,.035,'各倍率使用同一组30个种子；误差棒为运行均值95% t置信区间',ha='center',fontsize=9)
    save(fig,'04_噪声强度敏感性')


if __name__=='__main__':
    main()
