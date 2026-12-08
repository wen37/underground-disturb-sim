"""独立算例、观测边界及复用设计检查。"""
import inspect
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import observe, weighted, estimate_observed, metrics, improvement
from main import load_inputs, design, stream_rng


class ExperimentTests(unittest.TestCase):
    """阶段2关键行为测试集合。"""

    def test_noiseless_and_boundary(self):
        """核对无噪声相位恢复及范围；无输入；返回无。"""
        cfg, _ = load_inputs()
        for distance in cfg['distances_m']:
            obs = observe(distance, np.ones((2, 30)), cfg, np.random.default_rng(0), True)
            np.testing.assert_allclose(obs['distance'], distance, atol=2e-14, rtol=0)
        with self.assertRaises(ValueError):
            observe(200, np.ones((1, 30)), cfg, np.random.default_rng(0))

    def test_quadrature_independent(self):
        """核对四分之一周期独立算例；无输入；返回无。"""
        cfg, _ = load_inputs()
        distance = cfg['c_m_s']/(8*cfg['frequency_hz'])
        obs = observe(distance, np.full((1, 1), .5), cfg, np.random.default_rng(0), True)
        self.assertAlmostEqual(obs['I'][0,0], 0)
        self.assertAlmostEqual(obs['Q'][0,0], .5)
        self.assertAlmostEqual(obs['phase'][0,0], np.pi/2)

    def test_weights_and_metrics(self):
        """手算加权及毫米指标；无输入；返回无。"""
        self.assertAlmostEqual(weighted(np.array([[1.,3.]]), np.array([[3.,1.]]))[0], 1.5)
        stats = metrics(np.array([-.001,.003]))
        self.assertAlmostEqual(stats['bias_mm'], 1)
        self.assertAlmostEqual(stats['rmse_mm'], np.sqrt(5))
        self.assertAlmostEqual(stats['std_mm'], np.sqrt(8))
        self.assertAlmostEqual(stats['mae_mm'], 2)

    def test_reproducibility_and_inputs(self):
        """检查随机流与部署算法信息边界；无输入；返回无。"""
        cfg, _ = load_inputs()
        args = (20, np.ones((5,30)), cfg)
        a = observe(*args, stream_rng(1, 'x', 'noise'))
        b = observe(*args, stream_rng(1, 'x', 'noise'))
        np.testing.assert_array_equal(a['distance'], b['distance'])
        self.assertEqual(list(inspect.signature(estimate_observed).parameters), ['distances','echo_observed'])
        self.assertFalse(np.array_equal(stream_rng(1,'x','noise').normal(size=5), stream_rng(1,'y','noise').normal(size=5)))

    def test_design_reuse(self):
        """检查矩阵完整性和共享基准；无输入；返回无。"""
        cfg, _ = load_inputs()
        a,b,c = design(cfg)
        self.assertEqual((len(a),len(b),len(c)), (5,240,80))
        self.assertEqual(len({r['source_id'] for r in b}), 205)
        self.assertEqual(len({r['source_id'] for r in b+c}), 245)
        self.assertTrue({r['source_id'] for r in a} <= {r['source_id'] for r in b})
        self.assertTrue({r['source_id'] for r in c if r['sequence_id']=='S1'} <= {r['source_id'] for r in b})

    def test_variance_and_constant(self):
        """独立大样本检查方差与恒定权重；无输入；返回无。"""
        cfg, _ = load_inputs()
        for echo in [1., .5]:
            obs = observe(30, np.full((10000,30), echo), cfg, np.random.default_rng(88))
            self.assertLess(abs(np.std(obs['distance']-30, ddof=1)/(.001/echo)-1), .01)
            estimates = estimate_observed(obs['distance'], obs['echo_observed'])
            np.testing.assert_allclose(estimates['M1'], weighted(obs['distance'], np.full((10000,30), echo**2)), atol=2e-14, rtol=0)

    def test_paired_bootstrap(self):
        """用比例误差核对配对改善率；无输入；返回无。"""
        errors = np.array([1.,2.,3.,4.])
        result = improvement(errors, errors*.5, np.random.default_rng(0), 200)
        for key in ['eta_percent','ci_low','ci_high']:
            self.assertAlmostEqual(result[key], 50)


if __name__ == '__main__':
    unittest.main()
