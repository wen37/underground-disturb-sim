"""阶段2合成测距实验：设计、小规模检查、完整运行和已有结果报告。"""
import argparse
import csv
import gzip
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
from datetime import datetime, timezone
from uuid import uuid4
import numpy as np
from core import observe, estimate_observed, weighted, metrics, improvement

ROOT = Path(__file__).resolve().parent


def save_json(path, data):
    """保存JSON；输入路径和可序列化对象；返回无。"""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def write_csv(path, rows):
    """保存字典长表；输入路径和非空行列表；返回无。"""
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_inputs():
    """核实配置和阶段1快照；无输入；返回配置及48工况字典。"""
    cfg = json.loads((ROOT/'configs/experiment.json').read_text())
    provenance = json.loads((ROOT/'inputs/provenance.json').read_text())
    for name, digest in provenance['sha256'].items():
        assert hashlib.sha256((ROOT/'inputs'/name).read_bytes()).hexdigest() == digest
    with (ROOT/'inputs/stage1_results.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len({r['case_id'] for r in rows}) == 48
    expected = [(d, c) for d in cfg['diameters_um'] for c in cfg['concentrations_mg_m3']]
    assert sorted((float(r['diameter_um']), float(r['concentration_mg_m3'])) for r in rows) == sorted(expected)
    for row in rows:
        for key, value in {'wavelength_nm':600, 'particle_density_kg_m3':1000,
                           'refractive_index_real':1.5, 'refractive_index_k':.1,
                           'dust_path_length_m':1}.items():
            assert float(row[key]) == value
        assert row['status'] == 'SYNTHETIC_TEST'
        beta, trans = float(row['extinction_coefficient_m1']), float(row['transmittance'])
        assert np.isclose(np.exp(-2*beta), trans**2, rtol=1e-12, atol=1e-15)
        if float(row['concentration_mg_m3']) == 0:
            assert beta == 0 and trans == 1
    assert cfg['samples_per_batch'] == 30 and cfg['dust_path_length_m'] == 1
    assert all(0 < d < cfg['c_m_s']/(2*cfg['frequency_hz']) for d in cfg['distances_m'])
    return cfg, {r['case_id']:r for r in rows}


def design(cfg):
    """构建设计及共享观测映射；输入配置；返回A/B/C设计行。"""
    a, b, c = [], [], []
    for ri, distance in enumerate(cfg['distances_m'], 1):
        clean = f'R{ri}-C0'
        a.append(dict(condition_id=f'A-R{ri}', distance_m=distance, source_id=clean))
        for di, diameter in enumerate(cfg['diameters_um'], 1):
            for ci, concentration in enumerate(cfg['concentrations_mg_m3']):
                cid = f'B-D{di}-C{ci}-R{ri}'
                b.append(dict(condition_id=cid, diameter_id=f'D{di}', diameter_um=diameter,
                              concentration_id=f'C{ci}', concentration_mg_m3=concentration,
                              distance_m=distance, source_id=clean if ci == 0 else cid))
            for seq in ['S1', 'S2']:
                cid = f'C-D{di}-R{ri}-{seq}'
                c.append(dict(condition_id=cid, diameter_id=f'D{di}', diameter_um=diameter,
                              distance_m=distance, sequence_id=seq,
                              source_id=f'B-D{di}-C3-R{ri}' if seq == 'S1' else cid))
    assert (len(a), len(b), len(c)) == (5, 240, 80)
    return a, b, c


def stream_rng(seed, source, purpose):
    """由语义ID构造稳定独立随机流；输入种子、来源与用途；返回生成器。"""
    digest = hashlib.sha256(f'{source}:{purpose}'.encode()).digest()
    words = np.frombuffer(digest, dtype='<u4').tolist()
    return np.random.default_rng(np.random.SeedSequence([seed, *words]))


def export_design(cfg):
    """导出配置长表；输入配置；返回无。"""
    for label, rows in zip('ABC', design(cfg)):
        write_csv(ROOT/f'docs/design_2{label}.csv', rows)


def run(cfg, stage1, small=False):
    """执行完整或缩小批次数的实验；输入配置、阶段1数据和模式；返回运行目录。"""
    if small:
        cfg = dict(cfg, batches=20, bootstrap_repetitions=100)
    output = ROOT/'runs'/((datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))+'_'+uuid4().hex[:8])
    output.mkdir(parents=True, exist_ok=False)
    (output/'raw').mkdir()
    (output/'config_snapshot').mkdir()
    save_json(output/'config_snapshot/experiment.json', cfg)
    shutil.copytree(ROOT/'inputs', output/'input_snapshot')
    a_design, b_design, c_design = design(cfg)
    for label, rows in zip('ABC', [a_design, b_design, c_design]):
        write_csv(output/f'design_2{label}.csv', rows)
    cache, source_checks = {}, []

    # 原始观测按source_id只生成一次，A与恒定C序列均引用同一数据。
    for condition in b_design + [r for r in c_design if r['sequence_id'] == 'S2']:
        source = condition['source_id']
        if source in cache:
            continue
        n, m = cfg['batches'], cfg['samples_per_batch']
        mixed = condition.get('sequence_id') == 'S2'
        di = condition['diameter_id']
        if mixed:
            levels = np.repeat(np.arange(6), 5)
            sequence_rng = stream_rng(cfg['seed'], source, 'sequence')
            indexes = np.stack([sequence_rng.permutation(levels) for _ in range(n)])
        else:
            indexes = np.full((n, m), int(condition['concentration_id'][1:]))
        beta_values = np.array([float(stage1[f'{di}-C{i}']['extinction_coefficient_m1']) for i in range(6)])
        beta = beta_values[indexes]
        echo = np.exp(-2*beta*cfg['dust_path_length_m'])
        concentration = np.array(cfg['concentrations_mg_m3'])[indexes]
        obs = observe(condition['distance_m'], echo, cfg, stream_rng(cfg['seed'], source, 'noise'))
        errors = obs['distance'] - condition['distance_m']
        estimates = estimate_observed(obs['distance'], obs['echo_observed'])
        estimates['M3'] = weighted(obs['distance'], echo**2)
        stats = metrics(errors)
        predicted_std = cfg['sigma_distance0_m']*1000*np.sqrt(np.mean(1/echo**2))
        source_checks.append(dict(source_id=source, finite=bool(np.isfinite(errors).all()),
                                  observed_std_mm=stats['std_mm'], theoretical_std_mm=predicted_std,
                                  relative_std_difference=stats['std_mm']/predicted_std-1,
                                  constant_oracle_equal=bool(np.allclose(estimates['M1'], estimates['M3'], atol=1e-12, rtol=0)) if not mixed else None))
        cache[source] = dict(estimates=estimates, single=stats, echo_mean=float(echo.mean()),
                             theoretical_std_mm=predicted_std, condition=condition)
        fields = ['experiment_id','condition_id','sequence_id','batch_id','sample_id','source_observation_id',
                  'diameter_um','concentration_mg_m3','true_distance_m','dust_path_length_m','beta_ext_m1',
                  'echo_ratio_true','I','Q','echo_ratio_observed','phase_true_rad','phase_observed_rad',
                  'measured_distance_m','error_m','status']
        with gzip.open(output/'raw'/f'{source}.csv.gz', 'wt', encoding='utf-8', newline='', compresslevel=3) as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            for bi in range(n):
                for si in range(m):
                    valid = np.isfinite(errors[bi, si])
                    writer.writerow(['2C' if mixed else '2B', source, 'S2' if mixed else 'FIXED', bi, si,
                                     f'{source}:{bi}:{si}', '' if source.endswith('-C0') else condition['diameter_um'],
                                     concentration[bi,si], condition['distance_m'], cfg['dust_path_length_m'],
                                     beta[bi,si], echo[bi,si], obs['I'][bi,si], obs['Q'][bi,si],
                                     obs['echo_observed'][bi,si], obs['phi_true'], obs['phase'][bi,si],
                                     obs['distance'][bi,si], errors[bi,si], 'OK' if valid else 'NONFINITE_OBSERVATION'])
        if len(cache) % 25 == 0:
            print(f'已保存{len(cache)}/245组独立原始观测', flush=True)

    # 批次估计只落盘一次；设计映射使复用关系可追溯。
    batch_rows = []
    for source, item in cache.items():
        distance = item['condition']['distance_m']
        for method, estimates in item['estimates'].items():
            for bi, estimate in enumerate(estimates):
                batch_rows.append(dict(condition_id=source, source_id=source, batch_id=bi, method=method,
                                       true_distance_m=distance, estimated_distance_m=float(estimate),
                                       error_m=float(estimate-distance), valid_sample_count=cfg['samples_per_batch'], status='OK' if np.isfinite(estimate) else 'NONFINITE_ESTIMATE'))
    write_csv(output/'batch_results.csv', batch_rows)
    summaries, effects = [], []
    for experiment, rows in [('2A', a_design), ('2B', b_design), ('2C', c_design)]:
        for condition in rows:
            item = cache[condition['source_id']]
            common = dict(experiment=experiment, condition_id=condition['condition_id'], source_id=condition['source_id'],
                          diameter_um=condition.get('diameter_um', ''), concentration_mg_m3=condition.get('concentration_mg_m3', ''),
                          distance_m=condition['distance_m'], sequence_id=condition.get('sequence_id', 'FIXED'),
                          echo_ratio_mean=item['echo_mean'], theoretical_std_mm=item['theoretical_std_mm'])
            if experiment != '2C':
                summaries.append(dict(common, method='SINGLE', **item['single']))
            for method in (['M1', 'M2', 'M3'] if experiment == '2C' else ['M1']):
                summaries.append(dict(common, method=method, **metrics(item['estimates'][method]-condition['distance_m'])))
            if experiment == '2C':
                effect = improvement(item['estimates']['M1']-condition['distance_m'],
                                     item['estimates']['M2']-condition['distance_m'],
                                     stream_rng(cfg['seed'], condition['condition_id'], 'bootstrap'), cfg['bootstrap_repetitions'])
                effects.append(dict(common, **effect))
    write_csv(output/'summary.csv', summaries)
    write_csv(output/'improvement.csv', effects)
    save_json(output/'source_checks.json', source_checks)
    assert len(cache) == 245
    assert all(r['finite'] for r in source_checks)
    assert all(r['constant_oracle_equal'] is not False for r in source_checks)
    if not small:
        assert max(abs(r['relative_std_difference']) for r in source_checks) < .035
    checks = dict(passed=True, input_cases=48, A_configs=5, B_configs=240, C_configs=80,
                  unique_sources=len(cache), unique_batches=len(cache)*cfg['batches'],
                  unique_observations=len(cache)*cfg['batches']*30, statistical_std_tolerance=.035,
                  statistical_std_check_applied=not small, invalid_observations=0,
                  max_relative_std_difference=max(abs(r['relative_std_difference']) for r in source_checks))
    save_json(output/'checks.json', checks)
    save_json(output/'manifest.json', dict(data_type='合成参数模型计算数据', small=small,
              python=platform.python_version(), dependencies={p:importlib.metadata.version(p) for p in ['numpy','matplotlib','scipy']},
              random_rule='SeedSequence([seed, SHA256(source_id:purpose)按小端uint32展开])；用途noise/sequence/bootstrap分离',
              source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')},
              checks=checks))
    print(output, flush=True)
    return output


def main():
    """解析运行模式；输入命令行；返回无。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--design-only', action='store_true')
    parser.add_argument('--small', action='store_true')
    parser.add_argument('--report', type=Path, help='从既有运行目录制表绘图，不重新模拟')
    args = parser.parse_args()
    if args.report:
        from report import generate
        generate(args.report.resolve())
        return
    cfg, source = load_inputs()
    export_design(cfg)
    if not args.design_only:
        output = run(cfg, source, args.small)
        from report import generate
        generate(output)


if __name__ == '__main__':
    main()
