"""验证版本化扰动的边界、原版一致性和版本选择。"""
import math
import os
from pathlib import Path
from random import Random
import subprocess
import sys


def main():
    """功能：检查v1适配合同；入参无；返回无。"""
    workspace = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(workspace / 'lidar_dist/lidar_v1'))
    import dust_model as model
    cfg = model.load_config()
    count = 0
    # 覆盖近远距离、拟合外推、范围上限与原函数完全一致性。
    for distance in [2., 5., 10., 30.]:
        for concentration in [0., 20., 100., 810.]:
            result = model.measure(raw_range_m=distance, concentration_mg_m3=concentration,
                enabled=True, rng=Random(42), config=cfg)
            expected = distance * (1 + model.peer_model().phase_rel(concentration))
            assert result.valid and result.observed_range_m == expected
            assert math.isclose(result.bias_m, expected-distance, abs_tol=1e-14)
            count += 1
    # 非法输入必须拒绝，不能通过截断或生成有效值掩盖。
    for distance, concentration in [(0,20),(float('inf'),20),(5,-1),(5,811),(31,20)]:
        try:
            model.measure(raw_range_m=distance, concentration_mg_m3=concentration,
                enabled=True, rng=Random(42), config=cfg)
        except ValueError:
            count += 1
        else:
            raise AssertionError('非法输入未拒绝')
    # 在独立进程确认默认版本与旧版回退均指向正确目录。
    runtime = workspace / 'src/coal_heading_scene/runtime'
    for version in ['lidar_v1','lidar_v0']:
        env = dict(os.environ, LIDAR_DIST_VERSION=version)
        result = subprocess.check_output([sys.executable,'-c','from paths import DIST; print(DIST.name)'],
            cwd=runtime, env=env, text=True).strip()
        assert result == version
        count += 1
    print(f'{count} checks passed; distance-only, no added dropout')


if __name__ == '__main__':
    main()
