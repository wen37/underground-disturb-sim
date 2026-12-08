"""交付前独立核对已保存文件，并建立结果导航。"""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np


def main():
    """核对完整结果与历史文件；无输入；返回无。"""
    root = Path(__file__).resolve().parent
    run = root/'runs/20261126T090421Z_7fb114c4'
    report = run/'reports/20261126T090638Z_300f49'
    qa = json.loads((report/'qa/summary.json').read_text())
    assert len(qa) == 44 and all(v['exit_code'] == 0 for v in qa)
    preflight = json.loads((report/'qa/source_preflight.json').read_text())
    # 独立检查共享关系、落盘计数及抽样原始观测与估计一致性。
    with (run/'batch_results.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 245*1000*3
    assert len({(r['source_id'],r['batch_id'],r['method']) for r in rows}) == len(rows)
    selected = ['R1-C0','B-D1-C3-R1','C-D1-R1-S2']
    for source in selected:
        with gzip.open(run/'raw'/f'{source}.csv.gz', 'rt') as stream:
            raw = list(csv.DictReader(stream))
        assert len(raw) == 30000
        values = np.array([float(r['measured_distance_m']) for r in raw]).reshape(1000,30)
        amplitudes = np.array([float(r['echo_ratio_observed']) for r in raw]).reshape(1000,30)
        for method in ['M1','M2']:
            saved = np.array([float(r['estimated_distance_m']) for r in rows if r['source_id']==source and r['method']==method])
            expected = values.mean(axis=1) if method=='M1' else np.average(values, axis=1, weights=amplitudes**2)
            np.testing.assert_allclose(saved,expected,atol=1e-12,rtol=0)
        if source.endswith('S2'):
            concentration = np.array([float(r['concentration_mg_m3']) for r in raw]).reshape(1000,30)
            for value in [0,20,50,100,200,300]:
                assert np.all((concentration==value).sum(axis=1)==5)
    history = json.loads((root.parent/'docs/relocation_check.json').read_text())['historical_sha256']
    for name,digest in history.items():
        assert hashlib.sha256((root.parent/name).read_bytes()).hexdigest()==digest
    # 最终图表以报告脚本当前哈希标识，原运行清单保持不改。
    validation = dict(batch_rows=len(rows), sampled_raw_rows=90000, full_raw_sources=len(list((run/'raw').glob('*.gz'))),
                      preserved_stage1_files=len(history), pdf_checks_passed=len(qa),
                      source_preflight=preflight['summary'], report_source_sha256=hashlib.sha256((root/'report.py').read_bytes()).hexdigest(),
                      visual_review='22张最终图逐图查看：中文、坐标、区间和负值显示正常；恒定序列曲线重叠是数值相同所致')
    (root/'docs/delivery_checks.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2))
    # 交付入口指向已保存完整运行，不覆盖原始报告。
    relative_report = report.relative_to(root)
    lines = ['# 完整实验结果入口', '',
             f'[主要结果与全部80配置比较表](../{relative_report}/主要结果.md)', '',
             f'[逐配置统计CSV](../{run.relative_to(root)}/summary.csv)', '',
             f'[改善率与95%区间CSV](../{run.relative_to(root)}/improvement.csv)', '',
             f'[往返回波比矩阵](../{relative_report}/echo_ratio_percent.csv)', '',
             '完整运行：5个基准配置、240个固定配置、80个序列配置；共享后245组独立来源、245000批、7350000次观测。', '',
             '7项独立测试通过；所有来源STD相对理论最大差1.036%，小于3.5%检查容差；未出现无效观测。完整22张最终图的44项PDF字号/碰撞检查通过。', '',
             '无尘单次STD为0.993—1.004 mm，30次平均RMSE为0.178—0.192 mm。混合浓度下M2相对M1改善率为−0.045236%至1.856242%；4/40个逐配置95%区间完全高于0，不作总体多重检验显著性声明。M2与M3接近，恒定工况三种估计几乎相同。', '',
             '首次小规模运行因恒定权重浮点比较容差过紧而中止，旧目录和docs/small_run.log完整保留。容差从2e−14 m调整为1e−12 m后小规模与完整运行均通过；没有修改观测或算法以提高效果。', '',
             '全部结果是合成参数验证。真实材料参数、仪器调制频率、接收噪声及无尘回波距离关系仍待标定。']
    (root/'docs/results.md').write_text('\n'.join(lines)+'\n')
    readme = root/'README.md'
    readme.write_text(readme.read_text()+'\n## 已完成结果\n\n见[完整实验结果入口](docs/results.md)、[交付检查](docs/delivery_checks.json)。\n')
    parent = root.parent/'README.md'
    parent.write_text(parent.read_text()+'\n## 阶段2\n\n[回波强度与相位测距自适应加权](phase2_echo_ranging/README.md)：代码和结果独立保存，阶段1文件保持原样。\n')
    print(json.dumps(validation,ensure_ascii=False))


if __name__ == '__main__':
    main()
