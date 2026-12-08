"""v2适配的独立公式、非法输入及失效优先级验收。"""
import copy
import json
import math
from pathlib import Path
import unittest
from dust_model import DustAdapter


class Integration(unittest.TestCase):
    """独立预期值不调用生产适配器反向生成。"""
    def setUp(self):
        """建立明确允许的参考距离输入；无入参；返回无。"""
        self.config = {'enabled': True, 'concentration_mode': 'fixed', 'concentration_mg_m3': 100.,
                       'phi': [1., 0, 0, 0, 0, 0, 0, 0],
                       'psd_source': {'kind': 'example', 'reference': 'one-hot formula test'},
                       'policy': {'allow_device_transfer': True, 'allow_range_scaling': True,
                                  'allow_unverified_psd': True, 'allow_concentration_extrapolation': False}}
        self.raw = {'stamp_ns': 1000000000, 'frame_id': 'station', 'target_id': 'prism_optical_center',
                    'units': 'm,rad', 'valid': True, 'noise': True, 'reason': '', 'hit': '',
                    'range_m': 8.15, 'ideal_range_m': 8.149, 'azimuth_rad': .2, 'elevation_rad': .1}

    def evaluate(self, config=None, raw=None):
        """调用测试对象并验证严格JSON；输入可选配置和观测；返回两个输出。"""
        output = DustAdapter(config or self.config).measure(raw or self.raw)
        json.dumps(output, allow_nan=False)
        return output

    def test_formula_and_noise_once(self):
        """验证单档闭式公式及仪器噪声只加一次；无入参；返回无。"""
        obs, diag = self.evaluate()
        self.assertAlmostEqual(diag['bias_m'], -.14381297/1000, places=14)
        self.assertAlmostEqual(obs['range_m'], 8.15-.14381297/1000, places=14)
        self.assertEqual(obs['azimuth_rad'], .2)
        self.assertNotIn('ideal_range_m', obs)

    def test_disabled_and_zero(self):
        """验证关闭及零浓度透传；无入参；返回无。"""
        for option in ['disabled', 'zero']:
            cfg = copy.deepcopy(self.config)
            cfg['enabled'] = option != 'disabled'
            cfg['concentration_mg_m3'] = 0
            obs, _ = self.evaluate(cfg)
            for key in self.raw:
                if key != 'ideal_range_m':
                    self.assertEqual(obs[key], self.raw[key])

    def test_upstream_default_phi(self):
        """验证默认占位PSD标志与配置一致性；无入参；返回无。"""
        cfg = copy.deepcopy(self.config)
        cfg.update(phi=[.125]*8, concentration_mg_m3=300, use_upstream_default_phi=True)
        cfg['psd_source'] = {'kind': 'placeholder', 'reference': 'upstream default'}
        obs, diag = self.evaluate(cfg)
        self.assertEqual(obs['reason'], 'DUST_NO_LOCK')
        self.assertTrue({'PHI_PLACEHOLDER','C_OUT_OF_RANGE','NO_LOCK'}.issubset(diag['flags']))
        cfg['phi'] = [1.,0,0,0,0,0,0,0]
        self.assertEqual(self.evaluate(cfg)[0]['reason'], 'DUST_INPUT_INVALID')

    def test_bad_phi(self):
        """验证零和、负数、非有限、错误长度与未归一分数；无入参；返回无。"""
        for phi in [[0]*8, [-1, 2, 0, 0, 0, 0, 0, 0], [float('nan')]*8, [float('inf')]*8, [1], [.2]*8]:
            with self.subTest(phi=phi):
                cfg = copy.deepcopy(self.config)
                cfg['phi'] = phi
                obs, _ = self.evaluate(cfg)
                self.assertEqual(obs['reason'], 'DUST_INPUT_INVALID')
                self.assertIsNone(obs['range_m'])

    def test_bad_concentration_distance(self):
        """验证非法浓度和斜距；无入参；返回无。"""
        for value in [-1, float('nan'), float('inf')]:
            cfg = copy.deepcopy(self.config)
            cfg['concentration_mg_m3'] = value
            self.assertEqual(self.evaluate(cfg)[0]['reason'], 'DUST_INPUT_INVALID')
        for value in [0, -1, float('nan'), None]:
            raw = dict(self.raw, ideal_range_m=value)
            self.assertEqual(self.evaluate(raw=raw)[0]['reason'], 'DUST_INPUT_INVALID')

    def test_lock_and_geometry_priority(self):
        """验证粉尘失测与实体遮挡优先；无入参；返回无。"""
        cfg = copy.deepcopy(self.config)
        cfg['phi'] = [0]*7+[1]
        cfg['concentration_mg_m3'] = 30
        raw = dict(self.raw, ideal_range_m=40)
        obs, diag = self.evaluate(cfg, raw)
        self.assertEqual(obs['reason'], 'DUST_NO_LOCK')
        self.assertIsNone(diag['bias_m'])
        raw.update(valid=False, reason='OCCLUDED', range_m=None, azimuth_rad=None, elevation_rad=None)
        obs, diag = self.evaluate(cfg, raw)
        self.assertEqual(obs['reason'], 'OCCLUDED')
        self.assertEqual(diag['reason'], 'DUST_NO_LOCK')

    def test_domain_policies(self):
        """验证浓度外推拒绝及显式允许；无入参；返回无。"""
        cfg = copy.deepcopy(self.config)
        cfg['concentration_mg_m3'] = 600
        raw = dict(self.raw, ideal_range_m=1, range_m=1)
        self.assertEqual(self.evaluate(cfg, raw)[0]['reason'], 'DUST_OUT_OF_DOMAIN')
        cfg['policy']['allow_concentration_extrapolation'] = True
        self.assertTrue(self.evaluate(cfg, raw)[0]['valid'])
        for flag in ['allow_range_scaling', 'allow_unverified_psd', 'allow_device_transfer']:
            test = copy.deepcopy(self.config)
            test['policy'][flag] = False
            self.assertEqual(self.evaluate(test, dict(self.raw, ideal_range_m=10))[0]['reason'], 'DUST_OUT_OF_DOMAIN')

    def test_sequence_reset_missing(self):
        """验证半开时段、缺失、过期及时间回退确定性；无入参；返回无。"""
        cfg = copy.deepcopy(self.config)
        cfg.update(concentration_mode='sequence', segments=[{'start_s': 0, 'end_s': 2, 'concentration_mg_m3': 100}])
        adapter = DustAdapter(cfg)
        before = adapter.measure(self.raw)
        self.assertEqual(adapter.measure(dict(self.raw, stamp_ns=2000000000))[0]['reason'], 'DUST_INPUT_MISSING')
        self.assertEqual(adapter.measure(self.raw), before)
        cfg['valid_until_s'] = .5
        self.assertEqual(self.evaluate(cfg)[0]['reason'], 'DUST_INPUT_MISSING')

    def test_model_nan_exception_and_negative_output(self):
        """验证模型坏输出不会成为有效观测；无入参；返回无。"""
        adapter = DustAdapter(self.config)
        adapter.model.evaluate = lambda *a, **k: {'status': 'ok', 'tau_single': 1., 'flags': [], 'bias_m': float('nan'), 'd_sim': float('nan')}
        self.assertEqual(adapter.measure(self.raw)[0]['reason'], 'DUST_MODEL_INVALID')
        adapter.model.evaluate = lambda *a, **k: {'status': 'ok', 'tau_single': 1., 'flags': [], 'bias_m': -100., 'd_sim': -90.}
        self.assertEqual(adapter.measure(self.raw)[0]['reason'], 'DUST_MODEL_INVALID')


if __name__ == '__main__':
    unittest.main(verbosity=2)
