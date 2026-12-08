"""实验1补充：对数分箱质量权重与几何中点积分收敛性。"""
import csv
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# 复用原项目Mie接口，补充实验结果独立保存。
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from models.physics import mie_efficiencies
CFG=dict(wavelength_nm=658,particle_density_kg_m3=1450,refractive_index_real=1.54,
         refractive_index_k=.5,medium_refractive_index=1.0,exponent=1.467,
         scales_um=[50,60,70,80,90],concentration_mg_m3=100,bounds_um=[1,250],
         length_m=1,intervals=[100,200,400,800,1600,3200],threshold_percent=.1,
         method='exact truncated mass fractions and geometric bin midpoints')


def write(path,rows):
    """保存CSV；输入路径和字典列表；无返回值。"""
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    """计算所有网格与尺度并自动检查收敛；无入参；输出独立运行目录。"""
    out=ROOT/'runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    results=[]
    raw=[]
    levels=list(CFG['intervals'])
    first={s:None for s in CFG['scales_um']}
    previous={}
    prior_error={}
    # 每档网格重新计算节点和Mie效率；同材料Qext在五种质量谱间共享。
    for n in levels:
        edges=np.geomspace(1,250,n+1)
        d=np.sqrt(edges[:-1]*edges[1:])
        q=np.array([mie_efficiencies(float(v),CFG)['Qext'] for v in d])
        for scale in CFG['scales_um']:
            u=(edges/scale)**CFG['exponent']
            z=np.exp(-u[0])-np.exp(-u[-1])
            weights=np.exp(-u[:-1])*(-np.expm1(-(u[1:]-u[:-1])))/z
            contribution=3*1e-4/(2*1450)*weights*q/(d*1e-6)
            beta=float(contribution.sum())
            err=None if scale not in previous else abs(beta-previous[scale])/abs(beta)*100
            consecutive=err is not None and prior_error.get(scale) is not None and err<.1 and prior_error[scale]<.1
            if consecutive and first[scale] is None:
                first[scale]=n
            results.append(dict(scale_um=scale,intervals=n,mass_sum=float(weights.sum()),beta_m1=beta,transmittance=math.exp(-beta),attenuation_fraction=-math.expm1(-beta),relative_change_percent='' if err is None else err,two_consecutive_pass=consecutive))
            for i in range(n):
                raw.append(dict(scale_um=scale,intervals=n,bin=i+1,lower_um=edges[i],upper_um=edges[i+1],midpoint_um=d[i],mass_fraction=weights[i],Qext=q[i],beta_contribution_m1=contribution[i]))
            assert abs(weights.sum()-1)<1e-12
            previous[scale]=beta
            prior_error[scale]=err
        print('finished',n,flush=True)
        if n==levels[-1] and not all(first.values()):
            levels.append(n*2)
    recommended=max(first.values())
    summary=[dict(scale_um=s,first_converged_intervals=first[s],uniform_intervals=recommended,beta_at_uniform=next(r['beta_m1'] for r in results if r['scale_um']==s and r['intervals']==recommended)) for s in first]
    write(out/'results.csv',results)
    write(out/'raw_bins.csv',raw)
    write(out/'summary.csv',summary)
    (out/'config.json').write_text(json.dumps(CFG,indent=2),encoding='utf-8')
    # 两张图只读取当前实际计算结果，横轴明确为较细网格区间数。
    plt.rcParams.update({'font.size':10,'pdf.fonttype':42,'svg.fonttype':'none'})
    for field,name,ylabel in [('beta_m1','beta','Extinction coefficient (m⁻¹)'),('relative_change_percent','relative_change','Adjacent-grid relative change (%)')]:
        fig,ax=plt.subplots(figsize=(6.4,3.7))
        for scale in first:
            rows=[r for r in results if r['scale_um']==scale and r[field]!='']
            ax.plot([r['intervals'] for r in rows],[r[field] for r in rows],'o-',label=str(scale))
        ax.set_xscale('log',base=2)
        ax.set_xticks(levels,labels=[str(v) for v in levels])
        ax.set_xlabel('Number of intervals (finer grid for relative change)')
        ax.set_ylabel(ylabel)
        if field=='relative_change_percent':
            ax.set_yscale('log')
            ax.axhline(.1,color='black',linestyle='--',label='0.1% criterion')
        ax.legend(title='Scale (µm)',fontsize=8,frameon=False)
        fig.tight_layout()
        for ext in ['png','pdf','svg']:
            fig.savefig(out/(name+'.'+ext),dpi=300)
        plt.close(fig)
    manifest=dict(recommended_intervals=recommended,cases=len(results),mass_max_error=max(abs(r['mass_sum']-1) for r in results),source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (ROOT/'latest_run.txt').write_text(out.name)
    print(json.dumps(manifest),flush=True)


if __name__=='__main__':
    main()
