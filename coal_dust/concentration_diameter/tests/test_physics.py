"""独立参考值、单位与退化条件测试。"""
import math
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.physics import attenuation, mie_efficiencies
from main import load_design


class PhysicsTests(unittest.TestCase):
    """物理计算与设计矩阵测试集合。"""
    def test_reference(self):
        """核对Wiscombe官方算例；无输入；返回无。"""
        # 官方算法文档：m=1.5−0.1j，x=1000，独立固定参考值。
        material = dict(wavelength_nm=1000, refractive_index_real=1.5, refractive_index_k=.1)
        q = mie_efficiencies(1000/math.pi, material)
        self.assertAlmostEqual(q['Qext'], 2.0197025, places=6)
        self.assertAlmostEqual(q['Qsca'], 1.1069324, places=6)


    def test_units_and_limits(self):
        """核对解析结果与零值极限；无输入；返回无。"""
        value = attenuation(10, 100, 1, 1000, dict(Qext=2))
        self.assertAlmostEqual(value['extinction_coefficient_m1'], .03)
        self.assertAlmostEqual(value['transmittance'], math.exp(-.03))
        self.assertEqual(attenuation(10, 0, 1, 1000, dict(Qext=2))['transmittance'], 1)
        self.assertEqual(attenuation(10, 100, 0, 1000, dict(Qext=2))['transmittance'], 1)
        with self.assertRaises(ValueError):
            attenuation(10, -1, 1, 1000, dict(Qext=2))

    def test_design(self):
        """核对指定矩阵数值及笛卡尔积；无输入；返回无。"""
        rows, _ = load_design()
        self.assertEqual({r['diameter_um'] for r in rows}, {10,32.5,52.5,75,107.5,137.5,165,231})
        self.assertEqual({r['concentration_mg_m3'] for r in rows}, {0,20,50,100,200,300})
        self.assertEqual(len({(r['diameter_um'],r['concentration_mg_m3']) for r in rows}),48)

    def test_nonabsorbing_and_medium(self):
        """验证无吸收能量守恒及介质变换；无输入；返回无。"""
        m = dict(wavelength_nm=600, refractive_index_real=1.5, refractive_index_k=0)
        q = mie_efficiencies(1, m)
        self.assertAlmostEqual(q['Qabs'], 0, places=10)
        matched = dict(m, refractive_index_real=1.33)
        self.assertLess(abs(mie_efficiencies(1, matched, 1.33)['Qext']), 1e-12)


if __name__ == '__main__':
    unittest.main()
