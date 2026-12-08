"""汇总实际运行数据，计算运行级置信区间和随机数质量。"""
import argparse
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'deps'))
import numpy as np
from scipy import stats


def interval(values):
    """计算运行均值及t置信区间；输入重复指标；返回统计字典。"""
    a=np.array(values,dtype=float)
    sd=float(a.std(ddof=1)) if len(a)>1 else 0.0
    half=float(stats.t.ppf(.975,len(a)-1)*sd/np.sqrt(len(a))) if len(a)>1 else 0.0
    return {'mean':float(a.mean()),'sd':sd,'low':float(a.mean()-half),'high':float(a.mean()+half),'n':len(a)}


def main():
    """读取完整批次并输出汇总；输入数据根目录；返回无。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    root=args.root
    planned=json.loads((root/'planned_runs.json').read_text())
    perrun=[]
    quality=[]
    groups={}
    arrays={}
    index=[]
    for cfg in planned:
        name=f"{cfg['group']}_seed{cfg['seed']:02d}"
        path=root/'runs'/name
        audit=json.loads((path/'audit.json').read_text())
        manifest=json.loads((path/'manifest.json').read_text())
        assert audit['passed'] and manifest['status']=='captured'
        arrays[name]=np.load(path/'arrays.npz')
        quality.append({'run_id':name,'matched':audit['matched'],'missing':sum(audit['missing'].values()),
                        'duplicates':audit['duplicates'],'ideal_max_m':audit['ideal_max_error_m'],
                        'solver_truth_input':False,'wall_s':manifest['elapsed_wall_s'],'passed':True})
        for phase,m in audit['phases'].items():
            perrun.append(dict(run_id=name,**cfg,phase=phase,**m))
        groups.setdefault(cfg['group'],[]).append(audit['phases']['motion'])
        index.append({'run_id':name,'raw_file':f'runs/{name}/raw.jsonl.gz','raw_sha256':audit['raw_sha256'],
                      'aligned_file':f'runs/{name}/aligned.csv','audit_file':f'runs/{name}/audit.json'})
    assert len(index)==211
    summary={g:{k:interval([r[k] for r in runs]) for k in runs[0] if k!='n'} for g,runs in groups.items()}
    # 每个种子只取G5一次，不能用各组复用的随机序列虚增样本量。
    z=np.concatenate([arrays[f'G5_seed{s:02d}']['z'] for s in range(1,31)])
    n=len(z)
    noise=[]
    for c in range(8):
        mean=float(z[:,c].mean())
        sd=float(z[:,c].std(ddof=1))
        # 使用同时覆盖八通道的保守99.9%族错误率界限进行实现诊断。
        alpha=.001/8
        mean_limit=float(stats.norm.ppf(1-alpha/2)/np.sqrt(n))
        low=float(np.sqrt(stats.chi2.ppf(alpha/2,n-1)/(n-1)))
        high=float(np.sqrt(stats.chi2.ppf(1-alpha/2,n-1)/(n-1)))
        noise.append({'channel':c,'n':n,'mean':mean,'std':sd,'mean_limit':mean_limit,'std_low':low,'std_high':high,
                      'passed':bool(abs(mean)<=mean_limit and low<=sd<=high)})
    correlation=np.corrcoef(z,rowvar=False)
    # 跨组共用随机数与倍率缩放逐元素核对，保证公平对照。
    for seed in range(1,31):
        base=arrays[f'G5_seed{seed:02d}']
        for group in ['G1','G2','G3','G4','G5_half','G5_double']:
            assert np.array_equal(base['z'],arrays[f'{group}_seed{seed:02d}']['z'])
        assert np.array_equal(base['noise']*.5,arrays[f'G5_half_seed{seed:02d}']['noise'])
        assert np.array_equal(base['noise']*2,arrays[f'G5_double_seed{seed:02d}']['noise'])
    assert all(x['passed'] for x in noise)
    result={'summary':summary,'perrun':perrun,'quality':quality,'noise':noise,
            'correlation':correlation.tolist(),'max_abs_cross_correlation':float(np.max(np.abs(correlation-np.eye(8)))),
            'paired_streams_passed':True,'pilot':json.loads((root/'pilot_check.json').read_text()),'t29':float(stats.t.ppf(.975,29)),
            'raw_index':index}
    (root/'analysis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (root/'raw_index.json').write_text(json.dumps(index,indent=2))
    for name,rows in [('per_run_metrics',perrun),('quality_checks',quality),('noise_checks',noise)]:
        with (root/(name+'.csv')).open('w',newline='',encoding='utf-8-sig') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps({g:{k:summary[g][k] for k in ['rmse_x_mm','rmse3d_mm','p95_3d_mm']} for g in summary},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
