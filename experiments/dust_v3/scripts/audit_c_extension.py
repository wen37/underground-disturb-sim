"""核验实验C扩展数据和四张图，不重新调用模型。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
from PIL import Image


def main():
    """复核矩阵、原记录和PDF；输入输出与工具目录；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--tools',type=Path,required=True)
    args = parser.parse_args()
    root = args.output
    ws = Path(__file__).resolve().parents[3]
    result = root/'results/experiment_c'
    frame = pd.read_csv(result/'distance_sensitivity_full.csv',float_precision='round_trip')
    plan = json.loads((root/'reports/experiment_c_extension_plan.json').read_text())
    protected = {**plan['original_sha256'],**plan['model_sha256']}
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in protected.items())
    assert len(frame)==28 and frame.valid.all() and not frame.out_of_domain.any()
    assert len(frame[frame.record_origin=='original_8'])==8
    assert len(frame[frame.record_origin=='extension_20'])==20
    for row in frame.itertuples():
        config = json.loads((result/row.config_file).read_text())
        record = json.loads((result/row.output_file).read_text())
        assert config['raw_input']['ideal_range_m']==row.distance_m
        assert record['diagnostic']['bias_m']==row.bias_m
        assert row.scaling_residual_m==row.bias_m-row.calibration_bias_m*(row.distance_m/8.149)
        if row.concentration_mg_m3==0:
            assert row.bias_m==0 and pd.isna(row.observed_ratio)
        else:
            assert row.observed_ratio==row.bias_m/row.calibration_bias_m
    # 单独审计新增四图，避免覆盖原六图的审计记录。
    env = dict(os.environ,PYTHONPATH=str(ws/'experiments/dust_v3/tools/python'))
    checks = []
    for name in ['fig4a_distance_bias_heatmap','fig4b_bias_vs_distance','fig4c_distance_ratio','fig4d_ratio_comparison']:
        pdf = root/'figures/formal'/f'{name}.pdf'
        with Image.open(pdf.with_suffix('.png')) as image:
            assert min(image.info['dpi'])>=299.9
        for tool,extra in [('audit_pdf_text.py',['--min-pt','5']),
                           ('audit_figure_collisions.py',['--json-out',str(pdf.with_suffix('.collision.json'))])]:
            process = subprocess.run([sys.executable,str(args.tools/tool),str(pdf),*extra],capture_output=True,text=True,env=env)
            (pdf.parent/f'{name}.{tool}.txt').write_text(process.stdout+process.stderr)
            checks.append(dict(figure=name,tool=tool,returncode=process.returncode))
    source = subprocess.run([sys.executable,str(args.tools/'validate_figure.py'),
                            str(ws/'experiments/dust_v3/scripts/extend_distance_sensitivity.py')],capture_output=True,text=True)
    (root/'reports/experiment_c_source_preflight.txt').write_text(source.stdout+source.stderr)
    passed = all(item['returncode']==0 for item in checks) and source.returncode==0
    report = dict(passed=passed,data_rows=28,protected_files=len(protected),protected_unchanged=True,
                  zero_na_rows=4,pdf_checks=checks,source_returncode=source.returncode,
                  accepted_source_warnings='用户明确要求PNG300dpi和PDF，无需TIFF或600dpi。')
    (root/'reports/experiment_c_extended_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    assert passed, '图像审计未全部通过'


if __name__=='__main__':
    main()
