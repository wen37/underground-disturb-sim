"""以独立Gauss-Legendre积分交叉核查Simpson实验结果。"""
import csv
import json
from pathlib import Path
import numpy as np
from scipy.special import roots_legendre
from run import ROOT, CFG, efficiency


def main():
    """比较分段Gauss积分与全部已保存范围；无入参；保存检查CSV。"""
    out=ROOT/'runs'/(ROOT/'latest_run.txt').read_text().strip()
    with (out/'sensitivity.csv').open(encoding='utf-8-sig') as handle:
        rows=list(csv.DictReader(handle))
    x,w=roots_legendre(24)
    checks=[]
    # 以1 μm最大分段宽度加对数端点分段，独立于原对数Simpson网格。
    for row in rows:
        scale,low,high=[float(row[k]) for k in ['scale_um','lower_um','upper_um']]
        edges=np.unique(np.r_[np.linspace(low,high,int(np.ceil(high-low))+1),np.geomspace(low,high,128)])
        d=((edges[1:]+edges[:-1])[:,None]/2+(edges[1:]-edges[:-1])[:,None]/2*x).ravel()
        weights=((edges[1:]-edges[:-1])[:,None]/2*w).ravel()
        exponent=CFG['exponent']
        z=np.exp(-(low/scale)**exponent)-np.exp(-(high/scale)**exponent)
        f=exponent/scale*(d/scale)**(exponent-1)*np.exp(-(d/scale)**exponent)/z
        q=np.array([efficiency(v) for v in d])
        k=np.sum(weights*f*3*q/(2*1450*d*1e-6))
        rel=abs(k/float(row['kappa_m2_kg'])-1)
        checks.append(dict(scale_um=scale,lower_um=low,upper_um=high,gauss_kappa=k,relative_difference=rel,passed=bool(rel<1e-6)))
        print(scale,low,high,rel,flush=True)
    with (out/'independent_check.csv').open('w',newline='',encoding='utf-8-sig') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(checks[0]))
        writer.writeheader()
        writer.writerows(checks)
    assert all(r['passed'] for r in checks)


if __name__=='__main__':
    main()
