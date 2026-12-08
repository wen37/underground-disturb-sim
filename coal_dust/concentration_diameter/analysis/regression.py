"""六点合成数据的可选拟合演示，不代表真实模型优劣。"""
import numpy as np
from scipy.optimize import curve_fit


def exponential(c, y0, amplitude, rate):
    """计算指数函数；输入浓度及三个系数；返回功率比数组。"""
    return y0 + amplitude * np.exp(rate * c)


def inverse_square(c, a, b, c2):
    """计算倒二次函数；输入浓度及三个系数；返回功率比数组。"""
    return 1 / (a + b * c + c2 * c ** 2)


def fit(rows):
    """逐粒径演示拟合；输入结果行；返回拟合参数与训练误差，不作泛化评价。"""
    output = []
    for group in dict.fromkeys(r['diameter_id'] for r in rows):
        selected = [r for r in rows if r['diameter_id'] == group]
        x = np.array([r['concentration_mg_m3'] for r in selected])
        y = np.array([r['transmittance'] for r in selected])
        slope = selected[-1]['optical_depth'] / x[-1]
        for name, model, initial, bounds in [('exponential', exponential, [0, 1, -slope], ([-1, 0, -np.inf], [1, 2, 0])), ('inverse_square', inverse_square, [1, slope, slope*slope/2], ([1e-12, 0, 0], [np.inf]*3))]:
            try:
                params, _ = curve_fit(model, x, y, p0=initial, bounds=bounds, maxfev=20000)
                error = model(x, *params) - y
                output.append(dict(diameter_id=group, model=name, parameters=params.tolist(), training_rmse=float(np.sqrt(np.mean(error**2))), training_mae=float(np.mean(abs(error))), status='demonstration_only'))
            except (RuntimeError, ValueError) as exc:
                output.append(dict(diameter_id=group, model=name, status='fit_failed', reason=str(exc)))
    return output
