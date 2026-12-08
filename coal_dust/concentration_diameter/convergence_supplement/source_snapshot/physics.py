"""球形颗粒Mie消光与均匀光路衰减。"""
import math
import miepython


def positive(value, name, allow_zero=False):
    """检查有限物理参数；输入数值、名称、零值规则；返回浮点值。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{name}必须是数值')
    if not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f'{name}超出物理范围')
    return float(value)


def mie_efficiencies(diameter_um, material, n_env=1.0):
    """计算单粒径效率；输入直径μm、材料、介质折射率；返回效率字典。"""
    d = positive(diameter_um, 'diameter_um') * 1e-6
    wavelength = positive(material['wavelength_nm'], 'wavelength_nm') * 1e-9
    n = positive(material['refractive_index_real'], 'n')
    k = positive(material['refractive_index_k'], 'k', True)
    medium = positive(n_env, 'n_env')
    # efficiencies接收颗粒绝对折射率和真空波长；库内部处理介质相对量。
    qext, qsca, _, _ = miepython.efficiencies(complex(n, -k), d, wavelength, n_env=medium)
    qabs = float(qext - qsca)
    if min(qext, qsca, qabs) < -1e-9:
        raise ValueError('Mie效率超出数值容差')
    return dict(Qext=float(qext), Qsca=float(qsca), Qabs=qabs)


def attenuation(diameter_um, concentration_mg_m3, length_m, density, efficiency):
    """计算单个光路工况；输入直径、浓度、长度、密度和效率；返回SI结果。"""
    d = positive(diameter_um, 'diameter') * 1e-6
    c = positive(concentration_mg_m3, 'concentration', True) * 1e-6
    length = positive(length_m, 'length', True)
    rho = positive(density, 'density')
    mass = rho * math.pi * d ** 3 / 6
    number = c / mass
    cross = efficiency['Qext'] * math.pi * d ** 2 / 4
    beta = number * cross
    tau = beta * length
    return dict(particle_number_density_m3=number, extinction_cross_section_m2=cross,
                extinction_coefficient_m1=beta, optical_depth=tau,
                transmittance=math.exp(-tau), attenuation_fraction=-math.expm1(-tau))
