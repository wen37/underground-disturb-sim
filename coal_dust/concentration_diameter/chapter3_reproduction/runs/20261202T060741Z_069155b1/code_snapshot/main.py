"""第三章复算入口：分实验运行，所有输出独立保存。"""
import argparse
import csv
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
from datetime import datetime, timezone
from uuid import uuid4
import numpy as np
from models import attenuation, relative_index, correction_per_measured_m
from experiment_e2 import e2
from experiment_e4 import e4
import sys
import platform

ROOT=Path(__file__).resolve().parent


def read_csv(path):
    """读取CSV；输入路径；返回行列表。"""
    with path.open(encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    """保存非空字典表；输入路径和行；返回无。"""
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def domain(group, figure, output):
    """读取当前图读支持范围；输入组与图号；返回范围及核查状态。"""
    data=[r for r in read_csv(output/f'digitized_snapshot/figure{figure}.csv') if r['group']==group and r['status']=='REVIEWED']
    values=[float(r['concentration_mg_m3']) for r in data]
    return min(values),max(values),('VERIFIED' if all(r['status']=='REVIEWED' for r in data) else 'PROVISIONAL')


def e1(parameters, output):
    """运行衰减及截止距离；输入原表参数和目录；返回无。"""
    cfg=json.loads((output/'config_snapshot/analysis.json').read_text())
    rows, zero=[] ,[]
    table=parameters['table3_3']
    for i,group in enumerate(parameters['groups']):
        low,high,quality=domain(group,'3_10',output)
        for concentration in np.linspace(low,high,cfg['grid_points']):
            result=attenuation(float(concentration),table['a0'][i],table['a1'][i],cfg['comparison_path_length_m'],cfg['gamma0'])
            rows.append(dict(group=group,concentration_mg_m3=concentration,path_length_m=cfg['comparison_path_length_m'],
                             data_type='论文参数复算',domain_status=quality,**result))
        zero.append(dict(group=group,concentration_mg_m3=0,data_type='零浓度数学诊断，不证明标定有效',
                         beta_zero_crossing=-table['a0'][i]/table['a1'][i],
                         **attenuation(0,table['a0'][i],table['a1'][i],cfg['comparison_path_length_m'],cfg['gamma0'])))
    write_csv(output/'E1_results.csv',rows)
    write_csv(output/'E1_zero_diagnostics.csv',zero)
    write_csv(output/'E1_anomaly_intervals.csv',[dict(group=g,beta_nonpositive_upper_mg_m3=max(0,-table['a0'][i]/table['a1'][i]),zero_intercept=table['a0'][i],note='零浓度诊断；负截距组在该阈值以下T大于1，不作物理外推') for i,g in enumerate(parameters['groups'])])


def e3(parameters, output):
    """计算两个原表版本与符号解释；输入参数和目录；返回无。"""
    cfg=json.loads((output/'config_snapshot/analysis.json').read_text())
    rows=[]
    for i,group in enumerate(parameters['groups']):
        low,high,quality=domain(group,'3_18',output)
        for version in ['table3_4','table3_5']:
            coefficients={k:parameters['table3_4'][k][i] for k in ['b0','b1','b2']}
            if version=='table3_5':
                coefficients.update(parameters['table3_5_overrides'].get(group,{}))
            # 零浓度单独保留，即使估读坐标存在微小负偏移。
            for concentration in sorted(set([0.,*np.linspace(max(0,low),high,cfg['grid_points'])])):
                index=relative_index(concentration,list(coefficients.values()))
                for meaning in ['ratio_is_nprime_over_n','ratio_is_n_over_nprime']:
                    correction=correction_per_measured_m(index,meaning) if index>0 else None
                    rows.append(dict(group=group,version=version,interpretation=meaning,
                                     concentration_mg_m3=concentration,relative_index=index,
                                     correction_m_per_measured_m=correction,
                                     predicted_error_m_per_measured_m=-correction if correction is not None else None,
                                     domain_status=quality,data_type='论文参数复算',
                                     status='OK' if index>0 else 'NONPOSITIVE_INDEX'))
    write_csv(output/'E3_results.csv',rows)
    first={(r['group'],r['concentration_mg_m3']):r for r in rows if r['version']=='table3_4' and r['interpretation']=='ratio_is_nprime_over_n'}
    differences=[]
    for r in rows:
        if r['version']=='table3_5' and r['interpretation']=='ratio_is_nprime_over_n':
            prior=first[(r['group'],r['concentration_mg_m3'])]
            differences.append(dict(group=r['group'],concentration_mg_m3=r['concentration_mg_m3'],table3_4_index=prior['relative_index'],table3_5_index=r['relative_index'],delta_relative_index=r['relative_index']-prior['relative_index'],delta_correction_m_per_measured_m=r['correction_m_per_measured_m']-prior['correction_m_per_measured_m']))
    write_csv(output/'E3_version_difference.csv',differences)


def audit(output):
    """核查来源与图读状态；输入新运行目录；返回审计记录。"""
    source=json.loads((output/'provenance_snapshot/source.json').read_text())
    original=Path(source['pdf_path'])
    if not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest()!=source['pdf_sha256']:
        raise ValueError('原PDF不可访问或SHA256变化，不能沿用已核查来源')
    rows=[]
    for figure in ['3_10','3_18']:
        data=read_csv(output/f'digitized_snapshot/figure{figure}.csv')
        keys=[(r['point_id'],r['category']) for r in data]
        assert len(keys)==len(set(keys)), '重复图读记录'
        assert all(r['status'] in ['REVIEWED','EXCLUDED_OVERLAP'] for r in data)
        for row in data:
            if row['status']=='REVIEWED':
                assert float(row['concentration_mg_m3'])>=0
        rows.append(dict(figure=figure,total=len(data),reviewed=sum(r['status']=='REVIEWED' for r in data),excluded=sum(r['status']!='REVIEWED' for r in data)))
    record=dict(digitization=rows,physical_domain_confirmed=False,missing_evidence=['第三章实际光程','第三章实测距离','表中相对折射率与式3.27的唯一映射'])
    (output/'audit.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
    return record


def main():
    """解析统一入口并保存独立运行；输入命令行；返回无。"""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment',choices=['audit','E1','E2','E3','E4','all','implemented'],default='all')
    parser.add_argument('--report',type=Path,help='仅从指定历史运行重新制图与制表')
    args=parser.parse_args()
    if args.report:
        from report import generate_report
        print(generate_report(args.report.resolve()))
        return
    params=json.loads((ROOT/'paper_data/tables/coefficients.json').read_text())
    output=ROOT/'runs'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8])
    output.mkdir(parents=True,exist_ok=False)
    for source,target in [('configs','config_snapshot'),('paper_data/tables','tables_snapshot'),('paper_data/digitized','digitized_snapshot')]:
        shutil.copytree(ROOT/source,output/target)
    (output/'code_snapshot').mkdir()
    for path in ROOT.glob('*.py'):
        shutil.copy2(path,output/'code_snapshot'/path.name)
    shutil.copytree(ROOT/'tests',output/'code_snapshot/tests',ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(ROOT/'README.md',output/'README_snapshot.md')
    shutil.copytree(ROOT/'paper_data/provenance',output/'provenance_snapshot')
    shutil.copytree(ROOT/'docs',output/'docs_snapshot')
    audit(output)
    selected=['E1','E3','E2','E4'] if args.experiment in ['all','implemented'] else ([] if args.experiment=='audit' else [args.experiment])
    manifest=dict(experiments=selected,status='RUNNING',python=sys.version,platform=platform.platform(),dependencies={p:importlib.metadata.version(p) for p in ['numpy','scipy','matplotlib','PyYAML','Pillow']})
    try:
        for experiment in selected:
            {'E1':e1,'E2':e2,'E3':e3,'E4':e4}[experiment](params,output)
        manifest['status']='COMPUTED_WITH_DOCUMENTED_EVIDENCE_GAPS'
    except Exception as exc:
        manifest['status']='FAILED'
        manifest['error']=repr(exc)
        raise
    finally:
        manifest['files_sha256']={str(p.relative_to(output)):hashlib.sha256(p.read_bytes()).hexdigest() for p in output.rglob('*') if p.is_file()}
        (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    print(output)
    if selected:
        from report import generate_report
        print(generate_report(output))


if __name__=='__main__':
    main()
