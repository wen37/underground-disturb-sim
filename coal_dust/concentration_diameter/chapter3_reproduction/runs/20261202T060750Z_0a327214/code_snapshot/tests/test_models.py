"""独立手算点与异常边界检查。"""
import sys
from pathlib import Path
import unittest
import math
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from models import attenuation, relative_index, correction_per_measured_m, paper_accuracy


class ModelTests(unittest.TestCase):
    """检查原公式含义而非预设论文结论。"""

    def test_extinction_hand_calculation(self):
        """核对简单光学厚度；无输入；返回无。"""
        result = attenuation(100, .01, .001, 2)
        self.assertAlmostEqual(result['beta'], .11)
        self.assertAlmostEqual(result['transmittance'], math.exp(-.22))
        self.assertAlmostEqual(math.exp(-result['beta']*result['physical_cutoff_m']), .062)

    def test_no_clipping(self):
        """保留负消光和零消光行为；无输入；返回无。"""
        value = attenuation(0,-.0088,.00252)
        self.assertGreater(value['transmittance'],1)
        self.assertLess(value['cutoff_algebraic_m'],0)
        self.assertIsNone(value['physical_cutoff_m'])
        self.assertIsNone(attenuation(0,0,.001)['physical_cutoff_m'])
        self.assertEqual(attenuation(100,.01,.001,0)['transmittance'],1)

    def test_index_versions_and_sign(self):
        """核对多项式与两种符号解释；无输入；返回无。"""
        self.assertAlmostEqual(relative_index(100,[1.00001,4.0844e-7,2.889e-9]),1.000079734)
        self.assertAlmostEqual(correction_per_measured_m(1.001,'ratio_is_nprime_over_n'),.001)
        self.assertLess(correction_per_measured_m(1.001,'ratio_is_n_over_nprime'),0)

    def test_accuracy_sum_not_mean(self):
        """核对总和分母及零误差样本；无输入；返回无。"""
        self.assertAlmostEqual(paper_accuracy([.5,0,2],[1,0,3]),62.5)
        self.assertAlmostEqual(paper_accuracy([.5,1,2],[1,0,3]),37.5)
        self.assertIsNone(paper_accuracy([0,0],[0,0]))


if __name__ == '__main__':
    unittest.main()
