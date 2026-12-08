"""独立几何、误差传播和数据接口验证。"""
import json
import math
from pathlib import Path
import numpy as np
from measurement import generate_observation, solve_observation, calibration_from_config, cross_track


def verify():
    """执行独立数学断言；无输入；返回验证记录，失败抛出异常。"""
    cfg = json.loads(Path(__file__).with_name('config.json').read_text())
    cfg.update(range_sigma_m=0., angle_sigma_arcsec=0., prism_offset_m=[0, 0, 0])
    calibration = calibration_from_config(cfg)
    # 手工已知方位覆盖四象限与高差，避免仅验证正反函数互相抵消。
    for point, azimuth in [([10, 5, 1.8], 0), ([0, 15, 1.8], math.pi / 2),
                           ([-10, 5, 1.8], math.pi), ([0, -5, 1.8], -math.pi / 2)]:
        obs = generate_observation(point, 0, cfg, np.random.default_rng(0))
        assert abs(obs['range_m'] - 10) < 1e-12
        assert abs(obs['azimuth_rad'] - azimuth) < 1e-12
        assert np.max(np.abs(solve_observation(obs, calibration)['prism'] - point)) < 1e-12
    elevated = {'valid': True, 'range_m': 5., 'azimuth_rad': 0., 'elevation_rad': math.atan2(3, 4)}
    assert np.allclose(solve_observation(elevated, calibration)['prism'], [4, 5, 4.8], atol=1e-12)
    assert cross_track([.1, 20], cfg) == .1
    assert solve_observation({'valid': False}, calibration) is None
    # 独立的一阶误差传播：沿Y轴时横向标准差约为距离乘角标准差。
    cfg.update(range_sigma_m=.002, angle_sigma_arcsec=2)
    rng = np.random.default_rng(731)
    estimates = [solve_observation(generate_observation([0, 45, 1.8], 0, cfg, rng),
                                  calibration)['prism'] for _ in range(20000)]
    empirical = np.std(np.asarray(estimates), axis=0, ddof=1)
    predicted = [40 * math.radians(2 / 3600), .002, 40 * math.radians(2 / 3600)]
    assert np.all(np.abs(empirical / predicted - 1) < .04)
    return {'passed': True, 'empirical_std_xyz_m': empirical.tolist(),
            'predicted_std_xyz_m': predicted, 'trials': 20000,
            'criterion': '几何误差1e-12米；20000次独立观测标准差与一阶传播相差小于4%'}


if __name__ == '__main__':
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
