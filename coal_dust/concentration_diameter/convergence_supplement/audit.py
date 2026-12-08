"""从原始分箱独立复算汇总，验证收敛判据和报告数值。"""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from docx import Document

# 按运行标识定位证据，避免依赖当前工作目录。
ROOT=Path(__file__).resolve().parent
RUN=ROOT/'runs'/(ROOT/'latest_run.txt').read_text().strip()


def read(name):
    """读取CSV；输入名称；返回字典列表。"""
    with (RUN/(name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def main():
    """独立检查全部原始行；无入参；输出检查记录。"""
    groups=defaultdict(list)
    for row in read('raw_bins'):
        groups[int(row['scale_um']),int(row['intervals'])].append(row)
    results=read('results')
    assert len(results)==30 and len(groups)==30
    previous={}
    previous_error={}
    first={}
    max_mass=0
    for row in results:
        scale,n=int(row['scale_um']),int(row['intervals'])
        bins=groups[scale,n]
        assert len(bins)==n
        weights=[]
        terms=[]
        for i,b in enumerate(bins):
            lo,hi,d,w,q=[float(b[k]) for k in ['lower_um','upper_um','midpoint_um','mass_fraction','Qext']]
            assert math.isclose(lo,250**(i/n),rel_tol=1e-12)
            assert math.isclose(hi,250**((i+1)/n),rel_tol=1e-12)
            assert math.isclose(d,math.sqrt(lo*hi),rel_tol=1e-14)
            z=math.exp(-(1/scale)**1.467)-math.exp(-(250/scale)**1.467)
            expected=(math.exp(-(lo/scale)**1.467)-math.exp(-(hi/scale)**1.467))/z
            assert abs(w-expected)<1e-14
            weights.append(w)
            terms.append(3*1e-4/(2*1450)*w*q/(d*1e-6))
        beta=math.fsum(terms)
        max_mass=max(max_mass,abs(math.fsum(weights)-1))
        assert math.isclose(beta,float(row['beta_m1']),rel_tol=1e-13)
        assert abs(math.exp(-beta)-float(row['transmittance']))<1e-14
        if scale in previous:
            error=abs(beta-previous[scale])/abs(beta)*100
            assert abs(error-float(row['relative_change_percent']))<1e-10
            if previous_error.get(scale,float('inf'))<.1 and error<.1:
                first.setdefault(scale,n)
            previous_error[scale]=error
        else:
            assert row['relative_change_percent']==''
        previous[scale]=beta
    assert max_mass<1e-12
    summary=read('summary')
    assert all(first[int(s['scale_um'])]==int(s['first_converged_intervals']) for s in summary)
    doc=Document(ROOT/'实验1_积分收敛性补充报告.docx')
    for i,n in enumerate([100,200,400,800,1600,3200],1):
        for j,s in enumerate([50,60,70,80,90],1):
            row=next(r for r in results if int(r['intervals'])==n and int(r['scale_um'])==s)
            assert doc.tables[1].cell(i,j).text==f"{float(row['beta_m1']):.10f}"
            if n!=100:
                assert doc.tables[2].cell(i-1,j).text==f"{float(row['relative_change_percent']):.7f}"
    record=dict(passed=True,cases=30,raw_bins=sum(len(g) for g in groups.values()),mass_max_error=max_mass,first_converged=first,recommended=max(first.values()),report_tables_match=True)
    (ROOT/'audit.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record))


if __name__=='__main__':
    main()
