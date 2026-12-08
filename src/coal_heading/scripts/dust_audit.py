#!/usr/bin/env python3
"""独立复算粉尘公式和定位几何，审计实际运行日志。"""
import argparse
import csv
import json
import math
from pathlib import Path
import numpy as np


def reject_constant(value):
    """拒绝非标准JSON常量；输入字符串；抛出异常。"""
    raise ValueError('日志包含非法JSON常量：'+value)


def read(folder):
    """读取按时间代次索引的原始日志；输入运行目录；返回话题字典。"""
    result = {}
    for line in (folder/'stream.jsonl').read_text().splitlines():
        row = json.loads(line, parse_constant=reject_constant)
        result.setdefault(row['kind'], {})[(row['run'], row['stamp_ns'])] = row
    return result


def formula(params, phi, concentration, distance):
    """从交付JSON独立复算闭式公式，不导入生产代码；输入参数；返回偏差和光学厚度。"""
    delta, tau = 0., 0.
    for b, fraction in zip(params['bins'], phi):
        c = concentration*fraction
        x = c/100
        if b['family'] == 'linear':
            correction = b['a1']*x
        elif b['family'] == 'quad':
            correction = b['a2']*x*x
        elif b['family'] == 'power':
            correction = b['A']*x**b['q']
        else:
            raise ValueError('未知公式族')
        delta += correction
        tau += b['K_d']*c
    scale = distance/params['meta']['ref_distance_m']
    return -delta*scale/1000, tau*scale


def main():
    """审计实际工况及重置；输入成果目录和参数；返回无。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--params', type=Path, required=True)
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    params = json.loads(args.params.read_text())
    report, loaded, failures, historical = {}, {}, [], {}
    for folder in sorted(args.output.iterdir()):
        if not (folder/'run.json').exists():
            continue
        if (folder/'superseded_by.json').exists():
            historical[folder.name] = json.loads((folder/'superseded_by.json').read_text())
            continue
        data = read(folder)
        loaded[folder.name] = data
        config = json.loads((folder/'dust_config.json').read_text())
        metadata = json.loads((folder/'run.json').read_text())
        max_run = max(k[0] for k in data['raw'])
        rows, mismatches, counts, lateral_errors = [], [], {}, []
        classification_errors = 0
        max_projection, max_range_difference = 0., 0.
        for run in range(max_run+1):
            keys = [(run, ns) for ns in range(1000000000, 100000000000, 100000000)]
            if run < max_run:
                keys = [k for k in keys if k[1] <= max(ns for g, ns in data['raw'] if g == run)-100000000]
            for key in keys:
                if any(key not in data[k] for k in ['raw', 'truth', 'observation', 'diagnostic', 'estimate', 'route']):
                    mismatches.append([key, 'missing exact pair'])
                    continue
                raw, truth, obs, diag, est, route = [data[k][key] for k in ['raw', 'truth', 'observation', 'diagnostic', 'estimate', 'route']]
                ns = key[1]
                t = ns/1e9
                c = config.get('concentration_mg_m3', 0)
                if config['concentration_mode'] == 'sequence':
                    c = next(s['concentration_mg_m3'] for s in config['segments'] if s['start_s'] <= t < s['end_s'])
                bias, tau = formula(params, config['phi'], c, raw['ideal_range_m']) if config['enabled'] else (0., 0.)
                dust_lost = config['enabled'] and tau > params['limits']['tau_single_lock']
                reason = 'OCCLUDED' if not raw['valid'] else 'DUST_NO_LOCK' if dust_lost else ''
                if obs['valid'] != (not reason) or obs['reason'] != reason or est['valid'] != obs['valid']:
                    mismatches.append([key, 'validity/reason'])
                if 'ideal_range_m' in obs or 'ideal_range_m' in est or 'ideal_range_m' in route:
                    mismatches.append([key, 'ideal data leaked'])
                for field in ['frame_id', 'target_id', 'units', 'noise']:
                    if obs[field] != raw[field]:
                        mismatches.append([key, 'metadata '+field])
                if obs['dust'] != {k: v for k, v in diag.items() if k not in ['kind', 'run']}:
                    mismatches.append([key, 'diagnostic pairing'])
                if obs['valid']:
                    error = abs(obs['range_m']-raw['range_m']-bias)
                    max_range_difference = max(max_range_difference, error)
                    if error > 1e-12 or obs['azimuth_rad'] != raw['azimuth_rad'] or obs['elevation_rad'] != raw['elevation_rad']:
                        mismatches.append([key, 'range or angle'])
                    az, el, r = obs['azimuth_rad']+.35, obs['elevation_rad'], obs['range_m']
                    expected = [-1.9+r*math.cos(el)*math.cos(az), 5+r*math.cos(el)*math.sin(az), 2.1+r*math.sin(el)]
                    if max(abs(a-b) for a, b in zip(expected, est['position'])) > 1e-12:
                        mismatches.append([key, 'coordinate solve'])
                    if metadata['no_noise']:
                        u = [(truth['position'][i]-[-1.9, 5, 2.1][i])/raw['ideal_range_m'] for i in range(3)]
                        residual = math.dist(est['position'], [truth['position'][i]+u[i]*bias for i in range(3)])
                        max_projection = max(max_projection, residual)
                        if residual > 1e-10:
                            mismatches.append([key, 'radial error projection'])
                    cross = est['position'][0]
                    expected_route = 'OFF_ROUTE_LEFT' if cross < -.05 else 'OFF_ROUTE_RIGHT' if cross > .05 else 'ON_ROUTE'
                    if route['status'] != expected_route or abs(route['cross_track_m']-cross) > 1e-12:
                        mismatches.append([key, 'route classification'])
                    true_cross = truth['position'][0]
                    true_status = 'OFF_ROUTE_LEFT' if true_cross < -.05 else 'OFF_ROUTE_RIGHT' if true_cross > .05 else 'ON_ROUTE'
                    classification_errors += route['status'] != true_status
                    lateral_errors.append((cross-true_cross)*1000)
                elif any(obs[f] is not None for f in ['range_m', 'azimuth_rad', 'elevation_rad']) or est['position'] is not None or route['status'] != 'UNKNOWN' or route['cross_track_m'] is not None:
                    mismatches.append([key, 'stale invalid value'])
                counts[reason or 'VALID'] = counts.get(reason or 'VALID', 0)+1
                rows.append([run, ns, c, obs['valid'], reason, diag['bias_m'], est['position'][0] if est['valid'] else None,
                             truth['position'][0], route['status']])
        graph = json.loads((folder/'graph.json').read_text())
        graph_ok = graph['/total_station/observation']['publishers'] == ['dust_observer']
        for forbidden in ['/prism/truth', '/ground_truth', '/total_station/raw_observation', '/dust/diagnostic']:
            graph_ok &= not any(n in graph[forbidden]['subscribers'] for n in ['station_solver', 'route_monitor'])
        if not graph_ok:
            mismatches.append(['graph', 'publisher or truth isolation'])
        with (folder/'audited_samples.csv').open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['run', 'stamp_ns', 'c_mg_m3', 'valid', 'reason', 'bias_m', 'estimated_cross_m', 'true_cross_m', 'route_status'])
            writer.writerows(rows)
        report[folder.name] = {'passed': not mismatches, 'samples': len(rows), 'counts': counts,
                               'max_range_formula_residual_m': max_range_difference,
                               'max_radial_projection_residual_m': max_projection, 'graph_isolated': graph_ok,
                               'failures': mismatches[:30]}
        report[folder.name]['route'] = {'valid_sample_classification_errors': classification_errors,
                                        'lateral_rmse_mm': float(np.sqrt(np.mean(np.square(lateral_errors)))),
                                        'max_lateral_error_mm': max(map(abs, lateral_errors))}
        if mismatches:
            failures.append(folder.name)
        # GUI记录必须逐采样对应公开观测，不比较不同刷新时刻。
        gui = folder/'gui/gui_stream.jsonl'
        if gui.exists():
            compared, errors, history = 0, [], {}
            first_counts, resets = {}, []
            for line in gui.read_text().splitlines():
                d = json.loads(line)
                if d['kind'] == 'reset':
                    resets.append(d)
                if d['kind'] != 'display':
                    continue
                key = (d['run'], d['stamp_ns'])
                if key not in data['observation'] or key not in data['estimate']:
                    errors.append(key)
                    continue
                obs, est = data['observation'][key], data['estimate'][key]
                compared += 1
                if d['dust'] != obs['dust'] or d['estimate'] != est['position'] or d['valid'] != obs['valid'] or d['truth'] != data['truth'][key]['position']:
                    errors.append(key)
                group = history.setdefault(d['run'], [])
                first_counts.setdefault(d['run'], d['stats']['n'])
                if d['valid']:
                    error = (np.array(est['position'])-d['truth'])*1000
                    group.append(error)
                    if not np.allclose(error, d['error_mm'], rtol=0, atol=1e-12):
                        errors.append([key, 'gui error'])
                if group:
                    array = np.array(group)
                    if d['stats']['n'] != len(group) or abs(d['stats']['rmse']-float(np.sqrt(np.mean(np.sum(array*array, axis=1))))) > 1e-12:
                        errors.append([key, 'gui statistics'])
            report[folder.name]['gui'] = {'paired_display_records': compared, 'errors': errors[:20],
                                         'first_sample_counts': first_counts, 'reset_events': resets}
            if errors or not compared:
                failures.append(folder.name+'_gui')
    # 比较基线与其他工况的真实运动，并比较零浓度观测严格不变。
    comparisons = {}
    base = loaded['off']
    for name, data in loaded.items():
        errors, common_count = [], 0
        for kind in ['truth', 'body', 'raw']:
            for key, value in data[kind].items():
                ref = base[kind].get((0, key[1]))
                if ref is None:
                    continue
                fields = ['position'] if kind in ['truth', 'body'] else ['ideal_range_m', 'valid', 'reason']
                common_count += 1
                if any(value[f] != ref[f] for f in fields):
                    errors.append([kind, key])
        if name == 'zero':
            for key, obs in data['observation'].items():
                if key in base['observation'] and any(v != base['observation'][key].get(k) for k, v in obs.items() if k not in ['dust', 'kind', 'run']):
                    errors.append(['zero observation', key])
                if key in base['estimate'] and data['estimate'][key] != base['estimate'][key]:
                    errors.append(['zero estimate', key])
        comparisons[name] = {'common_records': common_count, 'differences': errors[:20]}
        if errors:
            failures.append(name+'_invariance')
    if args.baseline:
        old = {json.loads(line)['stamp_ns']: json.loads(line) for line in args.baseline.read_text().splitlines()}
        differences = [key for key, obs in base['observation'].items() if key[1] in old and any(obs[k] != v for k, v in old[key[1]].items())]
        comparisons['pre_integration'] = {'common_records': len(set(old) & {k[1] for k in base['observation']}), 'differences': differences[:20]}
        if differences:
            failures.append('pre_integration')
    if 'sequence' in loaded and 'reset' in loaded:
        reference, restarted = loaded['sequence'], loaded['reset']
        differences, count = [], 0
        for kind in ['raw', 'observation', 'diagnostic', 'estimate', 'route', 'truth']:
            for key, value in restarted[kind].items():
                other = reference[kind].get((0, key[1]))
                if other is None:
                    continue
                count += 1
                if any(v != other.get(k) for k, v in value.items() if k not in ['run', 'kind']):
                    differences.append([kind, key])
        comparisons['restart_and_clock_reset'] = {'common_records': count, 'differences': differences[:20]}
        if differences:
            failures.append('reset_reproducibility')
    summary = {'passed': not failures, 'runs': report, 'comparisons': comparisons, 'failed_checks': failures,
               'historical_failed_runs': historical}
    (args.output/'audit_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if failures:
        raise RuntimeError('独立审计未全部通过')


if __name__ == '__main__':
    main()
