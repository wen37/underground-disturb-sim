"""运行级验收脚本；所有检查结果写入实验子目录。"""
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from report import generate_report


def read_rows(path):
    """读取结果表；输入路径；返回记录列表。"""
    with path.open() as stream:
        return list(csv.DictReader(stream))


def check_run(run):
    """验收快照和数值；输入完整运行路径；返回检查字典。"""
    manifest = json.loads((run/'manifest.json').read_text())
    for relative, digest in manifest['files_sha256'].items():
        assert hashlib.sha256((run/relative).read_bytes()).hexdigest() == digest, relative
    rows = read_rows(run/'E2_comparison.csv')
    assert len(rows) == len({row['case_id'] for row in rows}) == 48
    for row in rows:
        if row['range_status'] == 'OUTSIDE_OBSERVED_SUPPORT':
            assert row['paper_transmittance'] == row['paper_minus_mie_T'] == ''
    cfg = json.loads((run/'config_snapshot/analysis.json').read_text())
    for row in read_rows(run/'E1_results.csv'):
        beta, transmittance = float(row['beta']), float(row['transmittance'])
        assert math.isfinite(transmittance)
        assert math.isclose(transmittance, math.exp(-beta*float(row['path_length_m'])))
        if beta > 0:
            assert math.isclose(math.exp(-beta*float(row['physical_cutoff_m'])), cfg['gamma0'])
        else:
            assert row['physical_cutoff_m'] == ''
    for row in read_rows(run/'E3_results.csv'):
        assert math.isclose(float(row['predicted_error_m_per_measured_m']), -float(row['correction_m_per_measured_m']), abs_tol=1e-15)
    attempts = json.loads((run/'E4_fit_attempts.json').read_text())
    assert len(attempts) == 64
    for row in read_rows(run/'E4_power_residuals.csv'):
        assert math.isclose(float(row['fitted_T'])-float(row['observed_T']), float(row['residual_T']), abs_tol=1e-14)
        assert row['point_id'] != 'P5-9'
    # 禁止报告读取当前配置、参数和图读；证明只读取所选历史快照。
    original_read = Path.read_text

    def historical_only(path, *args, **kwargs):
        """阻止访问当前输入；输入路径及读取参数；返回文件文本。"""
        for forbidden in [ROOT/'configs', ROOT/'paper_data/tables', ROOT/'paper_data/digitized']:
            if path.resolve().is_relative_to(forbidden):
                raise AssertionError('report读取当前输入：'+str(path))
        return original_read(path, *args, **kwargs)

    with patch.object(Path, 'read_text', historical_only):
        report = generate_report(run)
    # 使用独立临时运行测试损坏快照会被拒绝，不触碰历史结果。
    with tempfile.TemporaryDirectory(dir=ROOT/'tests') as directory:
        fake = Path(directory)
        (fake/'data.csv').write_text('changed')
        (fake/'manifest.json').write_text(json.dumps({'files_sha256':{'data.csv':hashlib.sha256(b'original').hexdigest()}}))
        try:
            generate_report(fake)
        except ValueError:
            pass
        else:
            raise AssertionError('未拒绝损坏快照')
    for relative, digest in manifest['files_sha256'].items():
        assert hashlib.sha256((run/relative).read_bytes()).hexdigest() == digest
    return dict(run=str(run), report=str(report), snapshot_hashes_verified=len(manifest['files_sha256']), e2_rows=48, fit_attempts=len(attempts), failed_attempts=sum(not a['success'] for a in attempts), current_input_access_blocked_during_report=True, corrupt_snapshot_rejected=True, report_preserves_original_hashes=True)


def main():
    """运行CLI与验收；输入命令行可选运行目录；返回无。"""
    records = []
    if len(sys.argv) > 1:
        run = Path(sys.argv[1]).resolve()
    else:
        # 实际检查独立入口与完整入口，独立结果全部保留。
        for experiment in ['audit', 'E1', 'E2', 'E3', 'E4', 'all']:
            command = [sys.executable, 'main.py', '--experiment', experiment]
            completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            records.append(dict(command=command, returncode=completed.returncode, stdout=completed.stdout, stderr=completed.stderr))
            (ROOT/'docs/cli_validation.json').write_text(json.dumps(records, ensure_ascii=False, indent=2))
            if completed.returncode:
                raise RuntimeError(completed.stderr)
            if experiment == 'all':
                run = Path(completed.stdout.splitlines()[0])
    result = check_run(run)
    protected = json.loads((ROOT/'paper_data/provenance/protected_sha256.json').read_text())
    changed = [name for name, digest in protected.items() if hashlib.sha256((ROOT.parents[2]/name).read_bytes()).hexdigest() != digest]
    assert not changed, changed
    result.update(protected_files_unchanged=len(protected), commands=records, unit_test_log='docs/unit_tests.log', visual_review='PENDING')
    (ROOT/'docs/final_validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='commands'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
