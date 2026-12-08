"""E2：读取既有Mie结果，与论文经验系数作有范围标记的对照。"""
import csv
import hashlib
import json
import shutil
import yaml
from pathlib import Path

from models import attenuation


def load_rows(path):
    """读取CSV；输入文件路径；返回字典行列表。"""
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def save_rows(path, rows):
    """保存结果表；输入路径和非空行；返回无。"""
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def e2(parameters, output):
    """运行模型对照；输入论文参数和新运行目录；返回无。"""
    root = Path(__file__).resolve().parent
    config = json.loads((output / 'config_snapshot/e2.json').read_text())
    source = (root / config['stage1_run']).resolve()
    rows = load_rows(source / 'results.csv')
    effective=yaml.safe_load((source/'config_snapshot/effective_material.yaml').read_text())
    scene=yaml.safe_load((source/'config_snapshot/experiment.yaml').read_text())
    if scene['medium_refractive_index']!=1.0 or effective['nature']!='synthetic_test':
        raise ValueError('阶段1介质或参数性质与对照前提不同')
    expected_d = parameters['representative_diameter_um']
    expected_c = [0, 20, 50, 100, 200, 300]
    pairs = [(float(r['diameter_um']), float(r['concentration_mg_m3'])) for r in rows]
    if len(pairs) != 48 or set(pairs) != {(d, c) for d in expected_d for c in expected_c}:
        raise ValueError('阶段1结果不是完整唯一的48工况矩阵')
    expected = {'wavelength_nm': 600, 'particle_density_kg_m3': 1000,
                'refractive_index_real': 1.5, 'refractive_index_k': .1,
                'dust_path_length_m': 1}
    for row in rows:
        for key, value in expected.items():
            if float(row[key]) != value:
                raise ValueError(f'实际历史参数与E2比较设置不同：{key}')

    # 保存源文件原样副本及哈希，不修改阶段1目录。
    snapshot = output / 'stage1_snapshot'
    snapshot.mkdir()
    shutil.copy2(source / 'results.csv', snapshot / 'results.csv')
    shutil.copytree(source / 'config_snapshot', snapshot / 'config_snapshot')
    hashes = {str(p.relative_to(source)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in source.rglob('*') if p.is_file() and
              (p.name == 'results.csv' or 'config_snapshot' in p.parts)}
    (output / 'E2_source.json').write_text(json.dumps(
        {'source_relative_to_experiment': config['stage1_run'], 'sha256': hashes,
         'material_type': '合成测试参数，不是经确认的煤样参数'}, ensure_ascii=False, indent=2))

    # 每组使用可辨认散点支持区间，不把整幅坐标轴范围当作实验范围。
    digitized = load_rows(output / 'digitized_snapshot/figure3_10.csv')
    comparisons, coefficients = [], []
    for i, group in enumerate(parameters['groups']):
        points = [p for p in digitized if p['group'] == group and p['status'] == 'REVIEWED']
        values = [float(p['concentration_mg_m3']) for p in points]
        low, high = min(values), max(values)
        reviewed = all(p['status'] == 'REVIEWED' for p in points)
        a0, a1 = parameters['table3_3']['a0'][i], parameters['table3_3']['a1'][i]
        group_rows = [r for r in rows if float(r['diameter_um']) == expected_d[i]]
        nonzero = next(r for r in group_rows if float(r['concentration_mg_m3']) > 0)
        mie_slope = float(nonzero['extinction_coefficient_m1']) / float(nonzero['concentration_mg_m3'])
        coefficients.append(dict(group=group, representative_diameter_um=expected_d[i],
                                 paper_intercept_m1=a0, paper_slope_per_mg_m3=a1,
                                 mie_intercept_m1=0, mie_slope_per_mg_m3=mie_slope,
                                 range_lower_mg_m3=low, range_upper_mg_m3=high,
                                 range_status='REVIEWED' if reviewed else 'PROVISIONAL'))
        for row in group_rows:
            concentration = float(row['concentration_mg_m3'])
            inside = low <= concentration <= high
            paper = attenuation(concentration, a0, a1) if inside else None
            status = ('IN_REVIEWED_OBSERVED_SUPPORT' if reviewed else 'PROVISIONAL_IN_RANGE') if inside else 'OUTSIDE_OBSERVED_SUPPORT'
            comparisons.append(dict(case_id=row['case_id'], group=group,
                                    representative_diameter_um=expected_d[i],
                                    concentration_mg_m3=concentration, path_length_m=1,
                                    range_status=status, mie_beta_m1=row['extinction_coefficient_m1'],
                                    mie_transmittance=row['transmittance'],
                                    paper_beta_m1=paper['beta'] if paper else None,
                                    paper_transmittance=paper['transmittance'] if paper else None,
                                    paper_minus_mie_T=paper['transmittance']-float(row['transmittance']) if paper else None,
                                    paper_output_status=paper['status'] if paper else 'NOT_EVALUATED',
                                    data_type='论文参数复算与合成参数模型对照'))
    save_rows(output / 'E2_comparison.csv', comparisons)
    save_rows(output / 'E2_coefficients.csv', coefficients)
    counts = {state: sum(r['range_status'] == state for r in comparisons)
              for state in sorted({r['range_status'] for r in comparisons})}
    (output / 'E2_checks.json').write_text(json.dumps(
        {'unique_complete_matrix': True, 'source_parameters_match': True,
         'rows': len(comparisons), 'range_counts': counts,
         'graph_support_reviewed': all(p['status'] in ['REVIEWED','EXCLUDED_OVERLAP'] for p in digitized), 'physical_domain_confirmed': False}, indent=2))
