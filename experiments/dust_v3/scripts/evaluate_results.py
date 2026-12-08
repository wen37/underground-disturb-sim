"""按时间与目标严格对齐真实实验记录，输出运行级统计和配对验证。"""
import argparse
from collections import defaultdict, Counter
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

RAW = ['/total_station/raw_observation', '/total_station/prism2/raw_observation']
OBS = ['/total_station/observation', '/total_station/prism2/observation']


def load_run(path):
    """读取正式计分窗口；输入运行目录；返回元数据和按话题时间索引的消息。"""
    meta = json.loads((path / 'manifest.json').read_text())
    data = defaultdict(dict)
    duplicates = Counter()
    with gzip.open(path / 'raw.jsonl.gz', 'rt') as stream:
        for row in map(json.loads, stream):
            ns = row['stamp_ns']
            if meta['start_s']*1e9 <= ns < (meta['start_s']+meta['duration_s'])*1e9:
                topic = row['topic']
                # 噪声诊断同刻有三路，保留通道标识；其他话题重复单独计数。
                key = (ns, row['message']['kind']) if topic == '/experiment/noise_diagnostic' else ns
                if key in data[topic]:
                    duplicates[topic] += 1
                data[topic][key] = row['message']
    meta['duplicates'] = dict(duplicates)
    return meta, data


def rmse(values):
    """计算有限样本均方根；输入数组；返回标量。"""
    values = np.asarray(values, dtype=float)
    return float(np.sqrt(np.mean(values**2))) if values.size else float('nan')


def evaluate(path, route):
    """评价一个真实运行；输入目录和路线标定；返回指标及逐帧表。"""
    meta, data = load_run(path)
    workspace = Path(__file__).resolve().parents[3]
    reference = json.loads((workspace / 'src/coal_heading/config/heading_reference.json').read_text())
    station = np.asarray(reference['station_xyz_m'])
    common = dict(run_id=path.name, noise=meta['range'], seed=meta['seed'],
                  concentration=meta['dust'].get('concentration_mg_m3') if meta['dust']['concentration_mode'] == 'fixed' else None,
                  concentration_mode=meta['dust']['concentration_mode'])
    rows, ranges, quality = [], [], []
    expected = round(meta['duration_s']*10)
    for i in range(2):
        keys = sorted(set(data[RAW[i]]) | set(data[OBS[i]]))
        for ns in keys:
            raw, obs = data[RAW[i]].get(ns), data[OBS[i]].get(ns)
            matched = raw is not None and obs is not None and raw['target_id'] == obs['target_id']
            # 测距评价取独立棱镜真值，内部理想距离只用于一致性核查。
            prism_truth = data[['/prism/truth', '/prism2/truth'][i]].get(ns)
            truth_range = None
            if prism_truth:
                assert prism_truth['header']['frame_id'] == 'world'
                point = np.array([prism_truth['point'][k] for k in 'xyz'])
                truth_range = float(np.linalg.norm(point-station))
            row = dict(**common, prism=i+1, stamp_ns=ns, sim_time_s=ns/1e9-meta['start_s'], matched=matched,
                       target_id=raw['target_id'] if raw else obs['target_id'],
                       raw_valid=bool(raw and raw['valid']), output_valid=bool(obs and obs['valid']),
                       true_range_m=truth_range, truth_matched=prism_truth is not None,
                       internal_range_residual_m=raw['ideal_range_m']-truth_range if raw and prism_truth else None,
                       raw_range_m=raw.get('range_m') if raw else None,
                       output_range_m=obs.get('range_m') if obs else None,
                       concentration_mg_m3=obs.get('dust', {}).get('concentration_mg_m3') if obs else None,
                       model_bias_m=obs.get('dust', {}).get('bias_m') if obs else None,
                       invalid_reason=obs.get('reason', '') if obs else 'MISSING_OUTPUT',
                       model_out_of_range=bool(obs and obs.get('dust', {}).get('reason') == 'DUST_OUT_OF_DOMAIN'),
                       truth_leak=bool(obs and 'ideal_range_m' in json.dumps(obs)),
                       injected_bias_m=None, residual_m=None, range_error_m=None, instrument_error_m=None)
            for field in ['azimuth_rad', 'elevation_rad']:
                row['raw_'+field] = raw.get(field) if raw else None
                row['output_'+field] = obs.get(field) if obs else None
            if matched and prism_truth and raw['valid'] and obs['valid']:
                row.update(injected_bias_m=obs['range_m']-raw['range_m'],
                           residual_m=obs['range_m']-raw['range_m']-obs['dust']['bias_m'],
                           range_error_m=obs['range_m']-truth_range, instrument_error_m=raw['range_m']-truth_range)
            rows.append(row)
        frame = pd.DataFrame([r for r in rows if r['prism'] == i+1])
        errors = frame['range_error_m'].dropna().to_numpy()*1000
        ranges.append(dict(**common, prism=i+1, samples=len(errors), mean_error_mm=float(np.mean(errors)),
                           rmse_mm=rmse(errors), p95_abs_mm=float(np.percentile(abs(errors), 95)),
                           injected_mean_mm=float(frame['injected_bias_m'].mean()*1000),
                           instrument_rmse_mm=rmse(frame['instrument_error_m'].dropna()*1000),
                           dust_rmse_mm=rmse(frame['injected_bias_m'].dropna()*1000),
                           noise_bias_cross_term_mm2=float((2*frame.instrument_error_m*frame.injected_bias_m).mean()*1e6)))
        quality.append(dict(**common, topic=OBS[i], expected_samples=expected, received_samples=len(frame),
                            raw_valid_fraction=float(frame.raw_valid.sum()/expected),
                            output_valid_fraction=float(frame.output_valid.sum()/expected),
                            matching_fraction=float((frame.matched & frame.truth_matched).sum()/expected),
                            model_out_of_range_fraction=float(frame.model_out_of_range.sum()/expected),
                            invalid_reasons=json.dumps(Counter(frame.loc[~frame.output_valid, 'invalid_reason']), ensure_ascii=False)))
    # 路线向量定义纵向，右手横向取(y,-x)，竖直为世界Z。
    longitudinal = np.array(route['end_xy_m'])-np.array(route['start_xy_m'])
    longitudinal = longitudinal/np.linalg.norm(longitudinal)
    lateral = np.array([longitudinal[1], -longitudinal[0]])
    positions = []
    for ns, est in sorted(data['/body/estimate'].items()):
        truth = data['/ground_truth'].get(ns)
        row = dict(**common, stamp_ns=ns, sim_time_s=ns/1e9-meta['start_s'],
                   concentration_mg_m3=data[OBS[0]].get(ns, {}).get('dust', {}).get('concentration_mg_m3'),
                   valid=est['valid'], reason=est.get('reason', ''), matched=truth is not None,
                   match_dt_ns=0 if truth else None, e_lateral_m=None, e_longitudinal_m=None, e_vertical_m=None,
                   e_3d_m=None, estimate_x_m=None, estimate_y_m=None, estimate_z_m=None,
                   truth_x_m=None, truth_y_m=None, truth_z_m=None)
        if truth:
            assert truth['header']['frame_id'] == 'world' and truth['child_frame_id'] == 'base_link'
            p = truth['pose']['pose']['position']
            true = np.array([p[k] for k in 'xyz'])
            row.update({f'truth_{k}_m': v for k, v in zip('xyz', true)})
            if est['valid']:
                assert est['frame_id'] == 'world' and est['reference_point'] == 'base_link'
                error = np.array(est['position'])-true
                row.update({f'estimate_{k}_m': v for k, v in zip('xyz', est['position'])})
                row.update(e_lateral_m=float(error[:2]@lateral), e_longitudinal_m=float(error[:2]@longitudinal),
                           e_vertical_m=float(error[2]), e_3d_m=float(np.linalg.norm(error)))
        positions.append(row)
    position = pd.DataFrame(positions)
    metrics = dict(**common, samples=int(position.e_3d_m.notna().sum()))
    for axis in ['3d', 'lateral', 'longitudinal', 'vertical']:
        metrics['rmse_'+axis+'_mm'] = rmse(position['e_'+axis+'_m'].dropna()*1000)
    quality.append(dict(**common, topic='/body/estimate', expected_samples=expected, received_samples=len(position),
                        raw_valid_fraction=None, output_valid_fraction=float(position.valid.sum()/expected),
                        matching_fraction=float(position.matched.sum()/expected), model_out_of_range_fraction=None,
                        invalid_reasons=json.dumps(Counter(position.loc[~position.valid, 'reason']), ensure_ascii=False)))
    observations = pd.DataFrame(rows)
    observations.to_csv(path / 'paired_observations.csv', index=False)
    position.to_csv(path / 'position_errors.csv', index=False)
    gate = dict(run_id=path.name, expected=expected, raw_samples=[len(data[t]) for t in RAW],
                complete=all(q['received_samples'] == expected and q['matching_fraction'] == 1 for q in quality),
                valid=all(q['output_valid_fraction'] == 1 for q in quality),
                max_residual_m=float(observations.residual_m.abs().max()), truth_leak=bool(observations.truth_leak.any()),
                max_independent_range_residual_m=float(observations.internal_range_residual_m.abs().max()),
                duplicates=meta['duplicates'])
    gate['unique_publishers'] = all(len(meta['graph'][topic]['publishers']) == 1 for topic in OBS)
    gate['solver_isolated'] = {entry[0] for entry in meta['solver_subscriptions']} == set(OBS+['/inclinometer/observation'])
    return ranges, metrics, quality, observations, position, gate, data


def main():
    """汇总试运行或正式结果；输入CLI路径与阶段；无返回值。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=['pilot', 'formal'], required=True)
    parser.add_argument('--dynamic-repeats', type=int, default=10)
    args = parser.parse_args()
    route = json.loads((Path.home() / 'cave_eval_ws/src/coal_heading/config/heading_route.json').read_text())
    paths = sorted(p for p in (args.output / 'results').iterdir() if (p.name.startswith('pilot_') if args.stage == 'pilot'
                   else p.name.startswith(('B_', 'D_'))) and '_failed_' not in p.name and (p / 'manifest.json').exists())
    tables = args.output / 'results' / (args.stage+'_summary')
    tables.mkdir(exist_ok=True)
    all_ranges, all_pos, all_quality, gates, frames, data_by_run = [], [], [], [], {}, {}
    for path in paths:
        ranges, pos, quality, obs, position, gate, data = evaluate(path, route)
        all_ranges.extend(ranges)
        all_pos.append(pos)
        all_quality.extend(quality)
        gates.append(gate)
        frames[path.name] = (obs, position)
        # 逐话题内容哈希用于严格配对，避免88组完整消息同时驻留内存。
        data_by_run[path.name] = {topic: hashlib.sha256(json.dumps(data[topic], sort_keys=True).encode()).hexdigest()
                                 for topic in RAW+['/experiment/ideal/p0', '/experiment/ideal/p1',
                                                   '/inclinometer/observation', '/ground_truth']}
    range_table, position_table = pd.DataFrame(all_ranges), pd.DataFrame(all_pos)
    range_table.to_csv(tables / 'range_metrics_per_run.csv', index=False)
    position_table.to_csv(tables / 'position_metrics_per_run.csv', index=False)
    pd.DataFrame(all_quality).to_csv(tables / 'data_quality_summary.csv', index=False)
    pair_checks, baseline_rows, frame_differences, position_differences = [], [], [], []
    prefix = 'pilot_' if args.stage == 'pilot' else ''
    for name, (obs, position) in frames.items():
        meta = json.loads((args.output / 'results' / name / 'manifest.json').read_text())
        base_name = f"{prefix}B_n{int(meta['range'])}_c0_s{meta['seed']}"
        if base_name not in frames:
            continue
        original = data_by_run[name]
        baseline = data_by_run[base_name]
        identical = all(original[t] == baseline[t] for t in RAW+['/experiment/ideal/p0', '/experiment/ideal/p1',
                                                                  '/inclinometer/observation', '/ground_truth'])
        pair_checks.append(dict(run_id=name, baseline=base_name, raw_noise_and_trajectory_identical=identical))
        for i in [1, 2]:
            r = range_table[(range_table.run_id == name) & (range_table.prism == i)].iloc[0]
            b = range_table[(range_table.run_id == base_name) & (range_table.prism == i)].iloc[0]
            baseline_rows.append(dict(run_id=name, baseline=base_name, kind='range'+str(i), delta_rmse_mm=r.rmse_mm-b.rmse_mm))
        r = position_table[position_table.run_id == name].iloc[0]
        b = position_table[position_table.run_id == base_name].iloc[0]
        baseline_rows.append(dict(run_id=name, baseline=base_name, kind='position', delta_rmse_mm=r.rmse_3d_mm-b.rmse_3d_mm))
        joined = obs.merge(frames[base_name][0], on=['stamp_ns', 'target_id'], suffixes=('', '_base'), validate='one_to_one')
        for row in joined.itertuples():
            frame_differences.append(dict(run_id=name, baseline=base_name, stamp_ns=row.stamp_ns, target_id=row.target_id,
                                          range_difference_m=row.output_range_m-row.output_range_m_base))
        joined_position = position.merge(frames[base_name][1], on='stamp_ns', suffixes=('', '_base'), validate='one_to_one')
        for row in joined_position.itertuples():
            position_differences.append(dict(run_id=name, baseline=base_name, stamp_ns=row.stamp_ns,
                                             delta_x_m=row.estimate_x_m-row.estimate_x_m_base,
                                             delta_y_m=row.estimate_y_m-row.estimate_y_m_base,
                                             delta_z_m=row.estimate_z_m-row.estimate_z_m_base))
    pd.DataFrame(pair_checks).to_csv(tables / 'paired_input_checks.csv', index=False)
    pd.DataFrame(baseline_rows).to_csv(tables / 'paired_baseline_comparison.csv', index=False)
    pd.DataFrame(frame_differences).to_csv(tables / 'paired_frame_differences.csv', index=False)
    pd.DataFrame(position_differences).to_csv(tables / 'paired_position_differences.csv', index=False)
    # 汇总运行级统计，帧只用于每次运行内部指标，不充当独立重复。
    summary = []
    for table, metrics, grouping in [
            (range_table[range_table.run_id.str.contains('B_')], ['mean_error_mm', 'rmse_mm', 'p95_abs_mm', 'injected_mean_mm'], ['noise', 'concentration', 'prism']),
            (position_table[position_table.run_id.str.contains('B_')], ['rmse_3d_mm', 'rmse_lateral_mm', 'rmse_longitudinal_mm', 'rmse_vertical_mm'], ['noise', 'concentration'])]:
        for group, subset in table.groupby(grouping):
            base = dict(zip(grouping, group))
            for metric in metrics:
                summary.append(dict(**base, metric=metric, runs=len(subset), mean=subset[metric].mean(),
                                    sd=subset[metric].std(ddof=1) if len(subset)>1 else None))
    pd.DataFrame(summary).to_csv(tables / 'concentration_summary.csv', index=False)
    # 双路偏差差值同刻匹配，保留时序和运行级汇总。
    bias_diff = []
    for name, (obs, position) in frames.items():
        pair = obs[obs.prism == 1].merge(obs[obs.prism == 2], on='stamp_ns', suffixes=('_1', '_2'), validate='one_to_one')
        for row in pair.itertuples():
            bias_diff.append(dict(run_id=name, stamp_ns=row.stamp_ns, bias_difference_m=row.injected_bias_m_2-row.injected_bias_m_1))
    pd.DataFrame(bias_diff).to_csv(tables / 'dual_prism_bias_difference.csv', index=False)
    passed = (len(paths) == (5 if args.stage == 'pilot' else 78+args.dynamic_repeats) and all(
        g['complete'] and g['valid'] and g['max_residual_m'] <= 1e-10 and g['max_independent_range_residual_m'] <= 1e-10
        and not g['truth_leak'] and not g['duplicates'] and g['unique_publishers'] and g['solver_isolated'] for g in gates)
        and all(p['raw_noise_and_trajectory_identical'] for p in pair_checks))
    if args.stage == 'formal':
        expected_names = {f'B_n{int(noise)}_c{c}_s{s}' for noise in [False, True]
                          for s in (range(10) if noise else [0]) for c in [0,100,300,500,800,1000,1500]}
        expected_names |= {'D_n0_s0'} | {f'D_n1_s{s}' for s in range(args.dynamic_repeats)}
        passed = passed and set(frames) == expected_names
        seed_hashes = [data_by_run[f'B_n1_c0_s{s}'][RAW[0]] for s in range(10) if f'B_n1_c0_s{s}' in data_by_run]
        passed = passed and len(set(seed_hashes)) == 10
        geometry_equal = all(len({data[t] for data in data_by_run.values()}) == 1 for t in
                             ['/experiment/ideal/p0', '/experiment/ideal/p1', '/ground_truth'])
        passed = passed and geometry_equal
    # 动态浓度逐帧验证，最后20秒必须严格恢复零偏差。
    transitions, segments, dynamic_obs, dynamic_pos = [], [], [], []
    for name, (obs, position) in frames.items():
        if 'D_' not in name:
            continue
        expected_c = np.array([0, 300, 800, 1500, 500, 0])[np.minimum(5, (obs.sim_time_s/20).astype(int))]
        correct = bool(np.array_equal(expected_c, obs.concentration_mg_m3.to_numpy()))
        restored = bool((obs.loc[obs.sim_time_s >= 100, 'injected_bias_m'] == 0).all())
        meta = json.loads((args.output / 'results' / name / 'manifest.json').read_text())
        baseline_name = f"{prefix}B_n{int(meta['range'])}_c0_s{meta['seed']}"
        baseline_position = frames[baseline_name][1]
        recovery = position[position.sim_time_s >= 100].merge(baseline_position, on='stamp_ns', suffixes=('', '_base'), validate='one_to_one')
        recovery_delta = np.column_stack([recovery['estimate_'+axis+'_m']-recovery['estimate_'+axis+'_m_base'] for axis in 'xyz'])
        recovery_max = float(np.linalg.norm(recovery_delta, axis=1).max())
        position_restored = len(recovery) == 200 and recovery_max <= 1e-10
        transitions.append(dict(run_id=name, samples=len(obs), concentrations_correct=correct, zero_restored=restored,
                                position_restored_to_baseline=position_restored, max_recovery_difference_m=recovery_max))
        dynamic_obs.append(obs)
        dynamic_pos.append(position)
        for segment in range(6):
            for prism in [1, 2]:
                own = obs[(obs.prism == prism) & (obs.sim_time_s >= 20*segment) & (obs.sim_time_s < 20*(segment+1))]
                segments.append(dict(run_id=name, segment=segment, kind='range'+str(prism), samples=len(own),
                                     mean_mm=own.range_error_m.mean()*1000, rmse_mm=rmse(own.range_error_m*1000)))
            own = position[(position.sim_time_s >= 20*segment) & (position.sim_time_s < 20*(segment+1))]
            segments.append(dict(run_id=name, segment=segment, kind='position', samples=len(own),
                                 mean_mm=own.e_3d_m.mean()*1000, rmse_mm=rmse(own.e_3d_m*1000)))
        passed = passed and correct and restored and position_restored
    pd.DataFrame(transitions).to_csv(tables / 'concentration_transition_checks.csv', index=False)
    pd.DataFrame(segments).to_csv(tables / 'dynamic_segment_metrics.csv', index=False)
    if dynamic_obs:
        pd.concat(dynamic_obs).to_csv(tables / 'dynamic_observations.csv', index=False)
        pd.concat(dynamic_pos).to_csv(tables / 'dynamic_position_errors.csv', index=False)
    pd.DataFrame([r for r in baseline_rows if 'D_' in r['run_id']]).to_csv(tables / 'dynamic_baseline_comparison.csv', index=False)
    gate = dict(passed=passed, runs=gates, pairing=pair_checks, transitions=transitions,
                matching='严格整数纳秒时间匹配，最大允许时间差0 ns；棱镜加target_id；不插值、不静默删失')
    if args.stage == 'formal':
        gate['geometry_identical_all_seeds'] = geometry_equal
        gate['distinct_baseline_seed_realizations'] = len(set(seed_hashes))
    (args.output / 'reports' / (args.stage+'_gate.json')).write_text(json.dumps(gate, ensure_ascii=False, indent=2))
    print(args.stage, 'PASS' if passed else 'FAIL', len(paths), 'runs', flush=True)
    assert passed, '存在未完成或不满足门槛的工况，见gate.json'


if __name__ == '__main__':
    main()
