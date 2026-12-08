"""读取实验D归档，绘制参考图式多面板动态响应；不运行仿真。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    """绘制两张代表运行和一张跨种子统计图；输入结果及审计目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--tools',type=Path,required=True)
    args = parser.parse_args()
    root = args.output
    dest = root/'figures/dynamic_dashboard'
    dest.mkdir(exist_ok=True)
    sys.path.insert(0,str(args.tools))
    from audit_panel_alignment import require_matplotlib_panel_alignment
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['DejaVu Sans'],
                         'font.size':9,'axes.labelsize':9,'axes.titlesize':10,'legend.fontsize':8,
                         'pdf.fonttype':42,'svg.fonttype':'none','axes.spines.top':False,
                         'axes.spines.right':False,'legend.frameon':False})
    hashes = {}

    def load(relative):
        """记录来源哈希并按原精度读取；输入相对路径；返回表格。"""
        path = root/relative
        hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        return pd.read_csv(path,float_precision='round_trip')

    obs = load('results/formal_summary/dynamic_observations.csv')
    pos = load('results/formal_summary/dynamic_position_errors.csv')
    assert len(obs)==26400 and len(pos)==13200
    assert obs.output_valid.all() and obs.matched.all() and pos.valid.all() and pos.matched.all()
    outputs = []

    def decorate(ax, letter, title, ylabel, recovery=False):
        """设置时间轴、面板标题和浓度边界；输入轴及文字；返回无。"""
        ax.set_title(f'{letter}  {title}',loc='left',pad=30)
        ax.set_xlabel('Relative simulation time (s)')
        ax.set_ylabel(ylabel)
        ax.set_xlim(100 if recovery else 0,120)
        ax.set_xticks([100,105,110,115,120] if recovery else [0,20,40,60,80,100,120])
        ax.grid(axis='y',color='#dddddd',linewidth=.5)
        if not recovery:
            for t in [20,40,60,80,100]:
                ax.axvline(t,color='#bbbbbb',ls=':',lw=.7,zorder=0)

    def legend(ax):
        """把图例放在数据区域外；输入坐标轴；返回无。"""
        ax.legend(loc='lower left',bbox_to_anchor=(0,1.01),ncol=2,borderaxespad=0,
                  handlelength=1.6,columnspacing=.8)

    def save(fig,name):
        """审计等宽面板后导出300dpi及矢量图；输入图与名称；返回无。"""
        fig.canvas.draw()
        require_matplotlib_panel_alignment(fig,json_out=dest/f'{name}.alignment.json',strict=True)
        fig.savefig(dest/f'{name}.png',dpi=300)
        fig.savefig(dest/f'{name}.pdf')
        fig.savefig(dest/f'{name}.svg')
        plt.close(fig)
        outputs.append(name)

    # 两张主图共享布局与误差尺度，避免视觉比例误导无噪声/有噪声对比。
    for noisy in [False,True]:
        name = f'D_n{int(noisy)}_s0'
        own = obs[obs.run_id==name].sort_values(['prism','stamp_ns'])
        body = pos[pos.run_id==name].sort_values('stamp_ns').reset_index(drop=True)
        base = load(f'results/B_n{int(noisy)}_c0_s0/position_errors.csv').sort_values('stamp_ns').reset_index(drop=True)
        assert len(body)==1200 and np.array_equal(body.stamp_ns,base.stamp_ns)
        rear = own[own.prism==1]
        assert np.array_equal(rear.concentration_mg_m3,np.array([0,300,800,1500,500,0])[(rear.sim_time_s//20).astype(int)])
        fig, axes = plt.subplots(2,3,figsize=(10.8,6.5))
        fig.subplots_adjust(left=.075,right=.98,bottom=.10,top=.80,wspace=.40,hspace=.85)
        fig.suptitle('Experiment D | '+('Noisy, seed 0' if noisy else 'Noise-free'),y=.98,fontsize=14)
        fig.text(.5,.92,'Dust concentration is identical in both runs; instrument noise affects measurements and positioning.',
                 ha='center',fontsize=9)
        ax = axes[0,0]
        # 末段延伸至120秒仅显示已知区间边界，不添加测量采样。
        ax.step(np.r_[rear.sim_time_s,120],np.r_[rear.concentration_mg_m3,0],where='post',color='#2166AC',lw=1.6,label='Concentration')
        decorate(ax,'a','Concentration schedule','Concentration (mg/m³)')
        ax.set_ylim(-50,1650); ax.set_yticks([0,500,1000,1500]); legend(ax)
        for i in [1,2]:
            ax = axes[0,i]
            prism = own[own.prism==i]
            ax.plot(prism.sim_time_s,prism.range_error_m*1000,color='#2166AC',lw=.65,label='Observed error')
            ax.plot(prism.sim_time_s,prism.model_bias_m*1000,color='#D55E00',ls='--',lw=1.25,label='Model bias')
            decorate(ax,chr(97+i),f'Prism {i}: range response','Range error (mm)')
            ax.set_ylim(-46,5); legend(ax)
        ax = axes[1,0]
        ax.plot(body.sim_time_s,body.e_3d_m*1000,color='#2166AC',lw=.7,label='With dust')
        ax.plot(base.sim_time_s,base.e_3d_m*1000,color='#009E73',lw=.7,label='Dust-free baseline')
        decorate(ax,'d','3D position response','3D error (mm)'); ax.set_ylim(-2,47); legend(ax)
        ax = axes[1,1]
        for field,color,label in [('lateral','#2166AC','Lateral'),('longitudinal','#D55E00','Longitudinal'),('vertical','#6A51A3','Vertical')]:
            ax.plot(body.sim_time_s,body[f'e_{field}_m']*1000,color=color,lw=.6,label=label)
        decorate(ax,'e','Directional position errors','Signed error (mm)'); ax.set_ylim(-47,7)
        ax.legend(loc='lower left',bbox_to_anchor=(0,1.01),ncol=3,fontsize=7,handlelength=1,columnspacing=.6,borderaxespad=0)
        ax = axes[1,2]
        final = body.sim_time_s>=100
        ax.plot(body.loc[final,'sim_time_s'],body.loc[final,'e_3d_m']*1000,color='#2166AC',lw=1.2,label='Recovered output')
        ax.plot(base.loc[final,'sim_time_s'],base.loc[final,'e_3d_m']*1000,color='#009E73',lw=.9,ls='--',label='Same-seed baseline')
        assert np.array_equal(body.loc[final,['estimate_x_m','estimate_y_m','estimate_z_m']].to_numpy(),
                              base.loc[final,['estimate_x_m','estimate_y_m','estimate_z_m']].to_numpy())
        decorate(ax,'f','Zero-concentration recovery','3D error (mm)',True); ax.set_ylim(-.15,6); legend(ax)
        save(fig,'figD_dashboard_noisy_seed0' if noisy else 'figD_dashboard_noise_free')

    # 统计阴影为十次独立种子在同一仿真时刻的均值±1样本SD，不是滤波置信区间。
    statistics = []
    for seed in range(10):
        own = pos[pos.run_id==f'D_n1_s{seed}'].sort_values('stamp_ns')
        base = load(f'results/B_n1_c0_s{seed}/position_errors.csv').sort_values('stamp_ns')
        assert np.array_equal(own.stamp_ns,base.stamp_ns)
        statistics.append(pd.DataFrame({'seed':seed,'stamp_ns':own.stamp_ns.to_numpy(),
                          'time_s':own.sim_time_s.to_numpy(),'dust_error_mm':own.e_3d_m.to_numpy()*1000,
                          'baseline_error_mm':base.e_3d_m.to_numpy()*1000,
                          'paired_position_difference_mm':np.linalg.norm(own[['estimate_x_m','estimate_y_m','estimate_z_m']].to_numpy()-
                              base[['estimate_x_m','estimate_y_m','estimate_z_m']].to_numpy(),axis=1)*1000}))
    records = pd.concat(statistics,ignore_index=True)
    agg = records.groupby(['stamp_ns','time_s']).agg({c:['mean','std'] for c in ['dust_error_mm','baseline_error_mm','paired_position_difference_mm']})
    agg.columns = ['_'.join(c) for c in agg.columns]
    agg = agg.reset_index()
    assert len(agg)==1200
    agg.to_csv(dest/'dynamic_ten_seed_statistics.csv',index=False,float_format='%.17g')
    fig, axes = plt.subplots(1,2,figsize=(10.8,3.6))
    fig.subplots_adjust(left=.075,right=.98,bottom=.18,top=.64,wspace=.30)
    fig.suptitle('Experiment D | 10 noisy seeds: mean ± 1 SD',y=.98,fontsize=13)
    t = agg.time_s.to_numpy()
    for field,color,label in [('dust_error_mm','#2166AC','With dust'),('baseline_error_mm','#009E73','Dust-free baseline')]:
        mean,sd = [agg[field+'_'+k].to_numpy() for k in ['mean','std']]
        axes[0].plot(t,mean,color=color,lw=1,label=label)
        axes[0].fill_between(t,mean-sd,mean+sd,color=color,alpha=.2)
    decorate(axes[0],'a','3D error across seeds','3D error (mm)'); legend(axes[0])
    field = 'paired_position_difference_mm'
    mean,sd = [agg[field+'_'+k].to_numpy() for k in ['mean','std']]
    axes[1].plot(t,mean,color='#D55E00',lw=1,label='Paired position difference')
    axes[1].fill_between(t,mean-sd,mean+sd,color='#D55E00',alpha=.2)
    decorate(axes[1],'b','Change from same-seed baseline','Position difference norm (mm)'); legend(axes[1])
    save(fig,'figD_dashboard_ten_seed_statistics')
    # 对新增文件单独执行审计，旧图和旧审计结果保持不变。
    env = dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1]/'tools/python'))
    audits = []
    for name in outputs:
        for tool,extra in [('audit_pdf_text.py',['--min-pt','5']),('audit_figure_collisions.py',['--json-out',str(dest/f'{name}.collision.json')])]:
            process = subprocess.run([sys.executable,str(args.tools/tool),str(dest/f'{name}.pdf'),*extra],capture_output=True,text=True,env=env)
            (dest/f'{name}.{tool}.txt').write_text(process.stdout+process.stderr)
            audits.append(dict(figure=name,tool=tool,returncode=process.returncode))
    assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    (dest/'validation.json').write_text(json.dumps(dict(audits=audits,source_sha256=hashes,originals_unchanged=True),indent=2))
    (dest/'README.md').write_text('''# 实验D多面板动态响应图

参照用户图片的信息布局，全部读取既有实验结果，没有重新运行仿真或平滑数据。
两张主图分别使用D_n0_s0、D_n1_s0；显示全部1200帧，末段200帧放大。
每张图：a浓度阶跃；b/c两棱镜模型偏差与实际测距误差；d三维定位及同种子无尘基线；e纵横垂向误差；f最后20秒恢复。
浓度是外部给定的阶跃函数，无噪声/有噪声设置的浓度曲线相同；噪声作用于距离、角度和倾角，并不随机改变浓度。
无噪声模型与实际测距误差近乎重合；有噪声图保留随机波动。最后20秒回到无尘基线，不表示有噪声定位误差归零。
第三张图使用种子0—9的全部数据，逐时刻统计均值±1样本标准差（ddof=1），不是滤波估计或置信区间。
其右图为||p_dust−p_baseline||，不是两个RMSE之差；阴影有时很窄是实际数据结果。
全部图PNG300DPI、PDF与SVG；CSV保存十种子逐时刻统计。原实验数据哈希保持不变。
''',encoding='utf-8')
    print(json.dumps(audits,indent=2))
    assert all(r['returncode']==0 for r in audits), '图像审计需要修复'


if __name__=='__main__':
    main()
