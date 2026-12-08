"""按交付要求审计真实结果，任何缺失均不得标记完成。"""
import argparse
import hashlib
import json
from pathlib import Path
import pandas as pd
from PIL import Image


def main():
    """检查文件、矩阵、样本、图像与进程；输入交付目录；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output
    checks = []

    def record(name, passed, evidence):
        """记录一个可核查要求；输入名称、结果和证据；无返回值。"""
        checks.append(dict(requirement=name, passed=bool(passed), evidence=evidence))

    # 明确列举用户要求的命名交付物，存在不等于内容通过。
    documents = ['environment_audit.md', 'data_pipeline.md', 'topic_registry.md', 'experiment_a_report.md',
                 'experiment_b_report.md', 'experiment_c_report.md', 'experiment_d_report.md',
                 'dust_v3_experiment_report.md', 'modifications.md', 'known_issues.md']
    for name in documents:
        p = out / 'reports' / name
        record('报告：'+name, p.exists() and p.stat().st_size > 100, str(p.relative_to(out)))
    tables = out / 'results/formal_summary'
    csv_files = ['range_metrics_per_run.csv', 'position_metrics_per_run.csv', 'concentration_summary.csv',
                 'paired_baseline_comparison.csv', 'data_quality_summary.csv', 'dynamic_observations.csv',
                 'dynamic_position_errors.csv', 'concentration_transition_checks.csv', 'dynamic_segment_metrics.csv',
                 'dynamic_baseline_comparison.csv', 'paired_frame_differences.csv', 'paired_position_differences.csv',
                 'dual_prism_bias_difference.csv']
    for name in csv_files:
        p = tables / name
        record('数据表：'+name, p.exists() and p.stat().st_size > 100, str(p.relative_to(out)))
    for name in ['integration_checks.csv', 'paired_observations.csv', 'integration_residuals.csv', 'publisher_check.txt']:
        p = out / 'results/experiment_a' / name
        record('A交付：'+name, p.exists() and p.stat().st_size > 100, str(p.relative_to(out)))
    for name in ['distance_sensitivity.csv', 'distance_scaling_comparison.csv']:
        p = out / 'results/experiment_c' / name
        record('C交付：'+name, p.exists() and p.stat().st_size > 100, str(p.relative_to(out)))
    # 缺少正式门槛时到此明确失败，避免用部分文件冒充完成。
    gate_path = out / 'reports/formal_gate.json'
    if gate_path.exists():
        gate = json.loads(gate_path.read_text())
        record('正式完整验收', gate['passed'], str(gate_path.relative_to(out)))
        expected = {f'B_n{int(n)}_c{c}_s{s}' for n in [False, True] for s in (range(10) if n else [0])
                    for c in [0,100,300,500,800,1000,1500]}
        expected |= {'D_n0_s0'} | {f'D_n1_s{s}' for s in range(10)}
        actual = {r['run_id'] for r in gate['runs']}
        record('77组B和11组D完整矩阵', actual == expected, dict(expected=88, actual=len(actual)))
        for name in sorted(expected):
            root = out / 'results' / name
            if not (root / 'manifest.json').exists():
                record(name, False, 'missing manifest')
                continue
            meta = json.loads((root / 'manifest.json').read_text())
            required = ['raw.jsonl.gz', 'noise.json', 'dust.json', 'world.sdf', 'run.launch.py', 'launch.log',
                        'sha256.json', 'paired_observations.csv', 'position_errors.csv']
            available = all((root / f).exists() and (root / f).stat().st_size > 0 for f in required)
            observations = pd.read_csv(root / 'paired_observations.csv') if available else pd.DataFrame()
            position = pd.read_csv(root / 'position_errors.csv') if available else pd.DataFrame()
            complete = available and len(observations) == 2400 and len(position) == 1200
            if complete:
                complete = (observations.groupby('prism').size().to_dict() == {1:1200, 2:1200}
                            and observations.matched.all() and observations.truth_matched.all()
                            and observations.output_valid.all() and position.valid.all() and position.matched.all()
                            and not observations.duplicated(['stamp_ns', 'target_id']).any()
                            and not position.duplicated('stamp_ns').any()
                            and observations.residual_m.abs().max() <= 1e-10
                            and observations.internal_range_residual_m.abs().max() <= 1e-10)
            record('逐工况：'+name, complete and meta['status'] == 'captured', dict(observations=len(observations), positions=len(position)))
        quality = pd.read_csv(tables / 'data_quality_summary.csv')
        record('数据质量分母与完整性', len(quality) == 264 and (quality.expected_samples == 1200).all()
               and (quality.output_valid_fraction == 1).all() and (quality.matching_fraction == 1).all(), '264条话题级质量记录')
        pairing = pd.read_csv(tables / 'paired_input_checks.csv')
        record('原始噪声和轨迹跨浓度严格配对', len(pairing) == 88 and pairing.raw_noise_and_trajectory_identical.all(), 'paired_input_checks.csv')
        dynamic = pd.read_csv(tables / 'concentration_transition_checks.csv')
        record('动态逐采样切换及归零', len(dynamic) == 11 and dynamic.concentrations_correct.all() and dynamic.zero_restored.all(), 'concentration_transition_checks.csv')
        distance = pd.read_csv(out / 'results/experiment_c/distance_sensitivity.csv')
        record('两浓度四距离敏感性', len(distance) == 8 and distance.scaling_residual_m.abs().max() <= 1e-10, 'distance_sensitivity.csv')
    else:
        record('正式完整验收', False, 'formal_gate.json尚未生成')
    # 检查最终图像格式、真实DPI、对应审计证据。
    figures = ['fig1_concentration_range', 'fig2_concentration_position', 'fig2b_paired_increment',
               'fig3_dynamic_n0', 'fig3_dynamic_n1', 'fig4_distance_sensitivity']
    for name in figures:
        root = out / 'figures/formal'
        exists = all((root / (name+suffix)).exists() for suffix in ['.png', '.pdf', '.svg', '.alignment.json', '.collision.json'])
        dpi = None
        if exists:
            with Image.open(root / (name+'.png')) as img:
                dpi = img.info.get('dpi')
        record('核心图：'+name, exists and dpi and min(dpi) >= 299.9, dict(dpi=dpi))
    audits = out / 'figures/formal/audit_summary.json'
    if audits.exists():
        rows = json.loads(audits.read_text())
        record('PDF文字与碰撞审计', len(rows) == 12 and all(r['returncode'] == 0 for r in rows), str(audits.relative_to(out)))
    else:
        record('PDF文字与碰撞审计', False, '审计文件缺失')
    # 原始模型及工程文件完整性独立复核。
    ws = Path(__file__).resolve().parents[3]
    original = json.loads((out / 'reports/source_sha256.json').read_text())
    changed = [name for name, digest in original.items() if hashlib.sha256((ws / name).read_bytes()).hexdigest() != digest]
    record('原始工程与v3公式参数不变', not changed, changed)
    active = []
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            command = (proc / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
        except (OSError, PermissionError):
            continue
        if str(out) in command and any(token in command for token in ['gzserver ', 'run_one.py --out', 'run_experiment.py --output']):
            active.append(dict(pid=int(proc.name), command=command))
    record('本次场景和批次进程已退出', not active, active)
    record('README操作入口', (out / 'README.md').exists(), 'README.md')
    result = dict(passed=all(r['passed'] for r in checks), checks=checks)
    (out / 'reports/completion_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(dict(passed=result['passed'], checks=len(checks), failed=[r['requirement'] for r in checks if not r['passed']]), ensure_ascii=False))
    assert result['passed'], '交付尚未全部满足，见completion_audit.json'


if __name__ == '__main__':
    main()
