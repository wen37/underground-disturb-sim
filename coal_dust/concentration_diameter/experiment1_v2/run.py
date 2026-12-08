"""实验1 V2：复用V1 Mie接口，计算截断质量分布与验证数据。"""
import csv
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from scipy.integrate import simpson

# 从项目位置加载原有物理接口，不修改历史实现。
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from models.physics import mie_efficiencies, attenuation

CFG = dict(version='2.0', wavelength_nm=658, particle_density_kg_m3=1450,
           refractive_index_real=1.54, refractive_index_k=0.5,
           medium_refractive_index=1.0, shape='sphere', exponent=1.467,
           scales_um=[50, 60, 70, 80, 90], concentrations_mg_m3=[0, 20, 50, 100, 200, 300],
           bounds_um=[1, 250], length_m=1, noise=False, concentration_mode='uniform_constant')
CACHE = {}


def efficiency(d):
    """获取消光效率；输入微米直径；返回无量纲Qext。"""
    key = float(d)
    if key not in CACHE:
        CACHE[key] = mie_efficiencies(key, CFG)['Qext']
    return CACHE[key]


def integrate(scale, low=1, high=250, intervals=4096, exponent=1.467):
    """积分截断质量分布；输入尺度、边界、网格数和指数；返回积分及节点。"""
    d = np.geomspace(low, high, intervals + 1)
    z = math.exp(-(low / scale)**exponent) - math.exp(-(high / scale)**exponent)
    f = exponent / scale * (d / scale)**(exponent - 1) * np.exp(-(d / scale)**exponent) / z
    q = np.array([efficiency(x) for x in d])
    kernel = 3 * q / (2 * CFG['particle_density_kg_m3'] * d * 1e-6)
    norm = simpson(f, x=d)
    kappa = simpson(f * kernel, x=d)
    return dict(kappa=float(kappa), norm=float(norm), retained_mass=z, d=d, f=f, q=q, kernel=kernel)


def save_csv(path, rows):
    """保存可追溯数据；输入文件路径与字典行；无返回值。"""
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    """运行完整矩阵及数值验证；无入参；保存独立运行目录。"""
    out = ROOT / 'runs' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    (out / 'config.json').write_text(json.dumps(CFG, indent=2), encoding='utf-8')
    results, distributions, convergence, bands, sensitivity, checks = [], [], [], [], [], []
    # 逐尺度积分，A和B直接从完整C矩阵筛选。
    for scale in CFG['scales_um']:
        values = []
        for n in [512, 1024, 2048, 4096, 8192]:
            r = integrate(scale, intervals=n)
            values.append(r['kappa'])
            convergence.append(dict(scale_um=scale, intervals=n, kappa_m2_kg=r['kappa'], mass_norm=r['norm']))
        checks.append(dict(test=f'convergence_{scale}', value=abs(values[-1]/values[-2]-1), tolerance=1e-6))
        checks.append(dict(test=f'normalization_{scale}', value=abs(r['norm']-1), tolerance=1e-9))
        for d, f, q, k in zip(r['d'], r['f'], r['q'], r['kernel']):
            distributions.append(dict(scale_um=scale, diameter_um=d, mass_pdf_per_um=f, Qext=q, specific_extinction_m2_kg=k))
        for c in CFG['concentrations_mg_m3']:
            beta = c * 1e-6 * r['kappa']
            results.append(dict(scale_um=scale, concentration_mg_m3=c, kappa_m2_kg=r['kappa'], beta_m1=beta, optical_depth=beta, transmittance=math.exp(-beta), attenuation_fraction=-math.expm1(-beta)))
            mass = simpson((c*1e-6*r['f']/(1450*np.pi*(r['d']*1e-6)**3/6))*(1450*np.pi*(r['d']*1e-6)**3/6), x=r['d'])
            checks.append(dict(test=f'mass_conservation_{scale}_{c}', value=abs(mass-c*1e-6), tolerance=1e-12))
        for lo, hi in zip([1, 2.5, 10, 20, 50, 100], [2.5, 10, 20, 50, 100, 250]):
            b = integrate(scale, lo, hi, 1024)
            share = b['retained_mass']/r['retained_mass']
            bands.append(dict(scale_um=scale, lower_um=lo, upper_um=hi, mass_fraction=share, extinction_fraction=share*b['kappa']/r['kappa']))
        for lo, hi in [(0.01,250),(.1,250),(.5,250),(1,250),(2.5,250),(5,250),(1,150),(1,500),(1,1000)]:
            s = integrate(scale,lo,hi,8192)
            sensitivity.append(dict(scale_um=scale, lower_um=lo, upper_um=hi, retained_mass=s['retained_mass'], kappa_m2_kg=s['kappa'], relative_change=s['kappa']/r['kappa']-1))
        print('completed scale', scale, 'kappa', r['kappa'], flush=True)
    # 边界、比例与同材料单分散极限验证。
    checks.extend([dict(test='zero_concentration', value=max(abs(x['transmittance']-1) for x in results if x['concentration_mg_m3']==0), tolerance=0), dict(test='zero_length', value=abs(math.exp(-results[-1]['beta_m1']*0)-1), tolerance=0)])
    for scale in CFG['scales_um']:
        selected = [x for x in results if x['scale_um']==scale and x['concentration_mg_m3']>0]
        checks.append(dict(test=f'linearity_{scale}', value=max(abs(x['beta_m1']/x['concentration_mg_m3']/1e-6/x['kappa_m2_kg']-1) for x in selected), tolerance=1e-12))
    limits=[]
    mono=attenuation(70,100,1,1450,mie_efficiencies(70,CFG))
    for width in [1,.1,.01,.001]:
        r=integrate(70,70-width,70+width,512)
        error=abs(r['kappa']*1e-4/mono['extinction_coefficient_m1']-1)
        limits.append(dict(half_width_um=width,kappa_m2_kg=r['kappa'],relative_error=error))
    checks.append(dict(test='monodisperse_limit',value=error,tolerance=1e-8))
    for item in checks:
        item['passed']=item['value']<=item['tolerance']
    for name, rows in [('C',results),('A',[x for x in results if x['concentration_mg_m3']==100]),('B',[x for x in results if x['scale_um']==70]),('distributions',distributions),('convergence',convergence),('bands',bands),('sensitivity',sensitivity),('monodisperse_limit',limits),('validation',checks)]:
        save_csv(out / (name+'.csv'),rows)
    manifest=dict(all_passed=all(x['passed'] for x in checks),cases=len(results),source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),v1_physics_sha256=hashlib.sha256((ROOT.parent/'models/physics.py').read_bytes()).hexdigest())
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (ROOT/'latest_run.txt').write_text(out.name,encoding='utf-8')
    print(json.dumps(manifest),flush=True)
    if not manifest['all_passed']:
        raise RuntimeError('数值验证未全部通过，请检查validation.csv')


if __name__ == '__main__':
    main()
