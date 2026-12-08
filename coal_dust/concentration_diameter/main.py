"""煤尘衰减统一入口，默认拒绝缺失材料参数的正式计算。"""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import shutil
import sys
from datetime import datetime, timezone
from uuid import uuid4
import yaml
from models.physics import mie_efficiencies, attenuation, positive
from visualization.plots import design, results

ROOT = Path(__file__).resolve().parent
KEYS = ['wavelength_nm', 'particle_density_kg_m3', 'refractive_index_real', 'refractive_index_k']


def write_json(path, data):
    """保存严格JSON；输入路径和数据；返回无。"""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def write_csv(path, rows):
    """保存结果表；输入路径与非空字典列表；返回无。"""
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_design():
    """读取配置并构建完整矩阵；无输入；返回矩阵与实验配置。"""
    experiment = yaml.safe_load((ROOT/'configs/experiment.yaml').read_text())
    positive(experiment['dust_path_length_m'], '光程', True)
    with (ROOT/'configs/particle_sizes.csv').open() as stream:
        diameters = list(csv.DictReader(stream))
    with (ROOT/'configs/concentrations.csv').open() as stream:
        concentrations = list(csv.DictReader(stream))
    rows = [dict(case_id=f"{d['diameter_id']}-{c['concentration_id']}", diameter_id=d['diameter_id'], diameter_um=positive(float(d['diameter_um']), '直径'), concentration_id=c['concentration_id'], concentration_mg_m3=positive(float(c['concentration_mg_m3']), '浓度', True), dust_path_length_m=experiment['dust_path_length_m']) for d in diameters for c in concentrations]
    if len(rows) != 48 or len({r['case_id'] for r in rows}) != 48:
        raise ValueError('必须是48个唯一工况')
    return rows, experiment


def export_design(rows):
    """导出设计长表与矩阵；输入设计行；返回无。"""
    write_csv(ROOT/'configs/experiment_matrix.csv', rows)
    header = '| 粒径直径 μm | ' + ' | '.join(f"{r['concentration_mg_m3']:g} mg/m³" for r in rows[:6]) + ' |'
    lines = ['# 数值模拟实验设计（预设值）', '', header, '|---|' + '---|'*6]
    for start in range(0, 48, 6):
        group = rows[start:start+6]
        lines.append(f"| {group[0]['diameter_id']} / {group[0]['diameter_um']:g} | " + ' | '.join(r['case_id'] for r in group) + ' |')
    (ROOT/'docs/experiment_matrix.md').write_text('\n'.join(lines)+'\n')
    design(rows, ROOT/'docs')


def verify(rows):
    """检查完整运行的物理约束；输入结果行；返回检查摘要，失败抛异常。"""
    for r in rows:
        assert all(math.isfinite(v) for v in r.values() if isinstance(v, (float, int)))
        assert 0 <= r['transmittance'] <= 1 and 0 <= r['attenuation_fraction'] <= 1
        assert abs(r['Qext']-r['Qsca']-r['Qabs']) < 1e-9
        direct = 3*r['concentration_mg_m3']*1e-6*r['Qext']/(2*r['particle_density_kg_m3']*r['diameter_um']*1e-6)
        assert math.isclose(direct, r['extinction_coefficient_m1'], rel_tol=1e-12, abs_tol=1e-15)
        if r['concentration_mg_m3'] == 0:
            assert r['transmittance'] == 1 and r['optical_depth'] == 0
    for group in {r['diameter_id'] for r in rows}:
        values = [r['transmittance'] for r in sorted(rows, key=lambda r:r['concentration_mg_m3']) if r['diameter_id']==group]
        assert all(a >= b for a,b in zip(values,values[1:]))
    return dict(passed=True, cases=len(rows), checks=['有限值与范围', '零浓度', '浓度单调性', '消光效率关系', '两种beta计算'], mie_calls=8)


def main():
    """执行设计或实验；输入命令行；返回退出码。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--design-only', action='store_true')
    parser.add_argument('--test-mode', action='store_true')
    parser.add_argument('--fit', action='store_true')
    args = parser.parse_args()
    rows, experiment = load_design()
    if args.design_only:
        export_design(rows)
        print('设计表：configs/experiment_matrix.csv；docs/experiment_matrix.md和.png')
        return 0
    # 测试材料只能进入tests/output，正式参数从configs读取。
    material_path = ROOT/('tests/synthetic_material.yaml' if args.test_mode else 'configs/material.yaml')
    material = yaml.safe_load(material_path.read_text())
    missing = [key for key in KEYS if material.get(key) is None]
    if missing:
        print('正式实验未运行；待确认参数：' + ', '.join(missing), file=sys.stderr)
        return 2
    for key in KEYS:
        positive(material[key], key, key=='refractive_index_k')
        if not material.get('sources', {}).get(key):
            raise ValueError(f'{key}缺少来源')
    if not args.test_mode and material.get('nature') == 'synthetic_test':
        raise ValueError('测试材料禁止正式运行')
    base = ROOT/('tests/output' if args.test_mode else 'runs')
    output = base/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8])
    output.mkdir(parents=True, exist_ok=False)
    snapshot = output/'config_snapshot'
    snapshot.mkdir()
    for path in (ROOT/'configs').glob('*'):
        if path.is_file():
            shutil.copy2(path, snapshot/path.name)
    shutil.copy2(material_path, snapshot/'effective_material.yaml')
    # 每粒径只调用一次Mie，随后展开不同质量浓度。
    cache = {}
    calculated = []
    for row in rows:
        d = row['diameter_um']
        if d not in cache:
            cache[d] = mie_efficiencies(d, material, experiment['medium_refractive_index'])
        calculated.append(dict(row, **{key:material[key] for key in KEYS}, **cache[d], **attenuation(d, row['concentration_mg_m3'], row['dust_path_length_m'], material['particle_density_kg_m3'], cache[d]), status='SYNTHETIC_TEST' if args.test_mode else 'MODEL_COMPUTED'))
    write_csv(output/'results.csv', calculated)
    # 绘图与A/B导出均从同一已落盘结果表读取。
    with (output/'results.csv').open() as stream:
        loaded = list(csv.DictReader(stream))
    for row in loaded:
        for key in row:
            if key not in {'case_id','diameter_id','concentration_id','status'}:
                row[key] = float(row[key])
    checks = verify(loaded)
    for name, key, value in [('A','concentration_id','C3'), ('B','diameter_id','D1')]:
        subset = [r for r in loaded if r[key] == value]
        write_csv(output/f'experiment_{name}.csv', subset)
        assert len(subset) == (8 if name=='A' else 6)
    checks['AB_selection'] = True
    results(loaded, output/'figures', args.test_mode)
    if args.fit:
        from analysis.regression import fit
        write_json(output/'fitted_models.json', {'warning':'合成指数机制数据，仅演示拟合，不证明真实模型优劣', 'fits':fit(loaded)})
    write_json(output/'checks.json', checks)
    hashes = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ['models','analysis','visualization'] for p in (ROOT/folder).glob('*.py')}
    hashes['main.py'] = hashlib.sha256((ROOT/'main.py').read_bytes()).hexdigest()
    write_json(output/'manifest.json', dict(data_type='模型计算数据', test_mode=args.test_mode, command=sys.argv, python=platform.python_version(), dependencies={n:importlib.metadata.version(n) for n in ['numpy','scipy','matplotlib','miepython','pyyaml']}, sources=material['sources'], source_sha256=hashes, configuration_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in snapshot.iterdir()}, checks=checks))
    print(output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
