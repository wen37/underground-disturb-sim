"""固定距离与参数扫描实验；所有输出写入显式指定的新目录。"""
import argparse
import csv
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
from random import Random
from zoneinfo import ZoneInfo
from openpyxl import Workbook, load_workbook
import dust_model

def validate_input(source, config):
    """功能：运行前校验固定输入；入参为输入字典和配置；返回无。"""
    for name in ['truth_range_m','raw_range_m','dust_concentration','sample_interval_s']:
        value=source.get(name)
        if type(value) not in (int,float) or not math.isfinite(value):
            raise ValueError(name+'必须为有限数值')
    if not 0<source['raw_range_m']<=config.max_input_range_m or source['truth_range_m']!=source['raw_range_m']:
        raise ValueError('固定理想输入要求raw=truth且距离位于配置范围')
    if not 0<=source['dust_concentration']<=config.max_concentration_mg_m3 or source.get('dust_concentration_unit')!='mg/m3':
        raise ValueError('浓度单位必须为mg/m3且位于配置范围')
    if source['sample_interval_s']<=0 or type(source.get('sample_count')) is not int or not 1<=source['sample_count']<=10000:
        raise ValueError('采样间隔为正，sample_count为1至10000整数')
    if type(source.get('seed')) is not int or not isinstance(source.get('experiment_id'),str) or not source['experiment_id'].strip():
        raise ValueError('seed为整数且experiment_id非空')

def main():
    """功能：执行固定输入和二维扫描；入参来自CLI；返回无。"""
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-root',type=Path,required=True)
    parser.add_argument('--model-config',type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    config=dust_model.load_config(args.model_config)
    source=json.loads((root/'fixed_case.json').read_text())
    validate_input(source,config)
    out=args.output_root/('fixed_'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%dT%H%M%S_%f'))
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    # 固定输入三组对照；每种模式仅初始化一次随机源。
    for mode in ['baseline','mock','research']:
        rng=Random(source['seed'])
        for index in range(source['sample_count']):
            raw=source['raw_range_m'];concentration=source['dust_concentration']
            result=dust_model.measure(raw_range_m=raw,concentration_mg_m3=concentration,enabled=True,rng=rng,mode=mode,config=config)
            rows.append({'experiment':'fixed','mode':mode,'sample_index':index,'raw_range_m':raw,'concentration_mg_m3':concentration,**asdict(result)})
    # 变化距离与浓度在声明域内扫描，包含低浓度与无回波分支。
    for mode in ['baseline','mock','research']:
        rng=Random(source['seed'])
        for raw in [config.max_input_range_m*f for f in [1/30,1/6,1/3,2/3,1]]:
            for concentration in [config.max_concentration_mg_m3*f for f in [0,.1,.25,.5,1]]:
                result=dust_model.measure(raw_range_m=raw,concentration_mg_m3=concentration,enabled=True,rng=rng,mode=mode,config=config)
                rows.append({'experiment':'sweep','mode':mode,'sample_index':len(rows),'raw_range_m':raw,'concentration_mg_m3':concentration,**asdict(result)})
    # 每行保留运行、版本和稳定样例标识，移动CSV后仍能追溯来源。
    for row in rows:
        row.update(run_id=out.name,model_version=dust_model.MODEL_VERSION,parameter_version=config.version,seed=source['seed'],case_id=f"{row['experiment']}:r{row['raw_range_m']}:c{row['concentration_mg_m3']}")
    assert sum(row['experiment']=='fixed' for row in rows)==3*source['sample_count']
    columns=list(rows[0])
    with (out/'measurements.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=columns);writer.writeheader();writer.writerows(rows)
    # Excel为结果快照；缺失观测保持空白，不能转为零误差。
    wb=Workbook();ws=wb.active;ws.title='测量结果';ws.append(columns)
    for row in rows:ws.append([row[key] for key in columns])
    ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
    for column in ws.columns:ws.column_dimensions[column[0].column_letter].width=22
    info=wb.create_sheet('参数与边界');info.append(['字段','值'])
    for key,value in dust_model.model_parameters(config).items():info.append([key,value])
    info.append(['data_source',dust_model.DATA_SOURCE]);info.append(['有效性说明','无回波留空；阈值为工程假设；不是设备标定结果'])
    info.column_dimensions['A'].width=36;info.column_dimensions['B'].width=95
    wb.save(out/'固定距离与扫描实验.xlsx')
    # 回读核对文件值，确认输出与内存中的真实实验记录一致。
    check=load_workbook(out/'固定距离与扫描实验.xlsx',read_only=True,data_only=True)
    assert check['测量结果'].max_row==len(rows)+1
    for actual,expected in zip(check['测量结果'].iter_rows(min_row=2,values_only=True),rows):
        for value,key in zip(actual,columns):
            want=expected[key]
            if type(want) is float:assert math.isclose(value,want,rel_tol=1e-12,abs_tol=1e-12)
            else:assert value==want
    check.close()
    with (out/'measurements.csv').open(encoding='utf-8-sig',newline='') as stream:
        saved=list(csv.DictReader(stream))
    assert len(saved)==len(rows)
    for actual,expected in zip(saved,rows):
        for key,want in expected.items():
            if want is None:assert actual[key]==''
            elif type(want) is float:assert math.isclose(float(actual[key]),want,rel_tol=1e-12,abs_tol=1e-12)
            else:assert actual[key]==str(want)
    manifest={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ['dust_model.py','run_fixed_distance.py']}
    config_path=Path(args.model_config) if args.model_config else dust_model.CONFIG_PATH
    manifest.update(model_config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),fixed_input_sha256=hashlib.sha256((root/'fixed_case.json').read_bytes()).hexdigest())
    # 通过仅表示本次生成和文件回读一致；物理与解析验收见独立测试证据。
    summary={'passed':True,'checks':{'input_schema':True,'fixed_cases_covered':True,'csv_all_fields_roundtrip':True,'excel_all_fields_roundtrip':True},'verification_scope':'input_validation_and_output_roundtrip_only; independent_model_tests_required','rows':len(rows),'model_name':dust_model.MODEL_NAME,'model_version':dust_model.MODEL_VERSION,'parameters':dust_model.model_parameters(config),'source_hashes':manifest,'no_return_rows':sum(not row['valid'] for row in rows),'data_source':dust_model.DATA_SOURCE}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    (out/'fixed_input_snapshot.json').write_text(json.dumps(source,ensure_ascii=False,indent=2)+'\n')
    (out/'model_config_snapshot.json').write_text(json.dumps(asdict(config),indent=2)+'\n')
    (out/'model_config_with_sources.json').write_bytes(config_path.read_bytes())
    print(json.dumps(summary,ensure_ascii=False,indent=2));print('RESULT',out)

if __name__=='__main__':
    main()
