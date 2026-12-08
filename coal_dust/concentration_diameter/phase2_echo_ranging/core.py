"""合成相位观测、仅依赖观测的估计器及统计量。"""
import numpy as np


def observe(distance, echo, config, rng, noiseless=False):
    """生成正交观测；输入距离、回波矩阵、配置及随机流；返回观测字典。"""
    scale = config['c_m_s'] / (4 * np.pi * config['frequency_hz'])
    if not 0 < distance < config['c_m_s'] / (2 * config['frequency_hz']):
        raise ValueError('距离必须处于单频无模糊范围内')
    phi = distance / scale
    sigma = 0 if noiseless else config['sigma_distance0_m'] / scale
    i = echo * np.cos(phi) + rng.normal(0, sigma, echo.shape)
    q = echo * np.sin(phi) + rng.normal(0, sigma, echo.shape)
    phase = np.mod(np.arctan2(q, i), 2 * np.pi)
    return dict(I=i, Q=q, echo_observed=np.hypot(i, q), phase=phase,
                distance=scale * phase, phi_true=phi)


def weighted(values, weights):
    """计算逐批加权均值；输入同形测距及非负权重；返回估计数组。"""
    if values.shape != weights.shape or np.any(weights < 0):
        raise ValueError('权重形状或符号无效')
    denominator = weights.sum(axis=1)
    return np.divide((values * weights).sum(axis=1), denominator,
                     out=np.full(len(values), np.nan), where=denominator > 0)


def estimate_observed(distances, echo_observed):
    """仅用观测求普通与自适应估计；输入测距及观测强度；返回M1/M2。"""
    return {'M1': np.mean(distances, axis=1),
            'M2': weighted(distances, echo_observed ** 2)}


def metrics(errors):
    """计算误差统计；输入米制误差数组；返回毫米制指标及样本计数。"""
    values = np.asarray(errors).ravel()
    finite = values[np.isfinite(values)] * 1000
    return dict(valid_count=len(finite), invalid_count=len(values)-len(finite),
                bias_mm=float(np.mean(finite)), std_mm=float(np.std(finite, ddof=1)),
                mae_mm=float(np.mean(np.abs(finite))),
                rmse_mm=float(np.sqrt(np.mean(finite**2))),
                max_abs_mm=float(np.max(np.abs(finite))))


def improvement(before, after, rng, repetitions):
    """计算配对改善率和区间；输入同批误差、随机流及次数；返回百分比结果。"""
    if not (np.isfinite(before).all() and np.isfinite(after).all()):
        return dict(eta_percent=None, ci_low=None, ci_high=None, ci_status='INVALID_BATCH')
    a, b = before**2, after**2
    if a.mean() == 0:
        return dict(eta_percent=None, ci_low=None, ci_high=None, ci_status='ZERO_BASELINE')
    samples = []
    for start in range(0, repetitions, 100):
        index = rng.integers(0, len(a), (min(100, repetitions-start), len(a)))
        samples.extend((100*(1-np.sqrt(b[index].mean(axis=1)/a[index].mean(axis=1)))).tolist())
    low, high = np.percentile(samples, [2.5, 97.5])
    return dict(eta_percent=float(100*(1-np.sqrt(b.mean()/a.mean()))),
                ci_low=float(low), ci_high=float(high), ci_status='OK')
