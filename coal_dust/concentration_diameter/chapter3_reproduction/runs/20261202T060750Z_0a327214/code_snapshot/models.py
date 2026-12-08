"""第三章原式复算；不自动修正论文参数或裁剪异常结果。"""
import math
import numpy as np


def attenuation(concentration, a0, a1, length=1.0, threshold=.062):
    """复算表3.3及式3.29；输入浓度、系数、光程和阈值；返回物理量与状态。"""
    if concentration < 0 or length < 0 or not 0 < threshold < 1:
        raise ValueError('浓度、光程或阈值无效')
    beta = a0 + a1 * concentration
    transmittance = math.exp(-beta * length)
    cutoff = -math.log(threshold) / beta if beta != 0 else None
    status = 'NEGATIVE_EXTINCTION' if beta < 0 else ('ZERO_EXTINCTION' if beta == 0 else 'OK')
    return dict(beta=beta, transmittance=transmittance, attenuation_fraction=1-transmittance,
                cutoff_algebraic_m=cutoff, physical_cutoff_m=cutoff if beta > 0 else None, status=status)


def relative_index(concentration, coefficients):
    """复算相对折射率多项式；输入浓度及三个系数；返回无量纲值。"""
    b0, b1, b2 = coefficients
    return b0 + b1 * concentration + b2 * concentration**2


def correction_per_measured_m(index_ratio, interpretation):
    """计算每米实测距离改正；输入相对折射率及解释；返回加回改正量。"""
    if index_ratio <= 0:
        raise ValueError('相对折射率必须为正')
    if interpretation == 'ratio_is_nprime_over_n':
        return index_ratio - 1
    if interpretation == 'ratio_is_n_over_nprime':
        return 1 / index_ratio - 1
    raise ValueError('必须显式选择相对折射率解释')


def paper_accuracy(correction, required_correction):
    """按式3.30计算准确度；输入改正量与所需改正量；返回百分数或空值。"""
    correction, required = np.asarray(correction), np.asarray(required_correction)
    if correction.shape != required.shape:
        raise ValueError('改正量必须逐样本配对')
    denominator = required.sum()
    return None if denominator == 0 else float(100 * (1 - np.abs(correction-required).sum()/denominator))


def exponential(concentration, y0, amplitude, rate):
    """计算论文指数透射比；输入浓度及三系数；返回透射比。"""
    return y0 + amplitude * np.exp(rate * np.asarray(concentration))


def inverse_quadratic(concentration, a, b, c):
    """计算论文倒二次透射比；输入浓度及三系数；返回数学结果。"""
    concentration = np.asarray(concentration)
    return 1 / (a + b*concentration + c*concentration**2)
