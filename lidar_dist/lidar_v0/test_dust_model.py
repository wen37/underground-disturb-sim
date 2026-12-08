"""独立解析、边界与随机机制检验；不调用被测函数生成期望值。"""
from dataclasses import replace
import math
from random import Random
import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from dust_model import ModelConfig, measure, load_config

class DustModelTests(unittest.TestCase):
    """功能：覆盖研究模型行为；入参为unittest上下文；返回测试结果。"""
    def setUp(self):
        """功能：准备简化解析配置；入参无；返回无。"""
        self.cfg = ModelConfig(extinction_per_mg_m3_m_inv=.01, detection_ratio_threshold=.1)

    def call(self, distance=5., concentration=10., **kwargs):
        """功能：传递默认测试输入；入参为距离、浓度和覆盖项；返回测量对象。"""
        values = dict(raw_range_m=distance, concentration_mg_m3=concentration,
                      enabled=True, rng=Random(42), config=self.cfg)
        values.update(kwargs)
        return measure(**values)

    def test_analytic_attenuation(self):
        """功能：检验tau=1解析样例；入参无；返回无。"""
        result = self.call()
        self.assertEqual(result.optical_depth, 1.)
        self.assertAlmostEqual(result.transmission, 0.36787944117144233, places=14)
        self.assertEqual(result.observed_range_m, 5.)

    def test_baseline_and_mock(self):
        """功能：验证直通和固定偏差独立分支；入参无；返回无。"""
        self.assertEqual(self.call(enabled=False).observed_range_m, 5.)
        self.assertEqual(self.call(mode='baseline').observed_range_m, 5.)
        self.assertEqual(self.call(mode='mock').observed_range_m, 5.02)

    def test_zero_dust(self):
        """功能：验证无尘相对透射为1；入参无；返回无。"""
        self.assertEqual(self.call(concentration=0).transmission, 1.)
        self.assertEqual(self.call(config=replace(self.cfg,extinction_per_mg_m3_m_inv=0.)).transmission,1.)

    def test_monotonicity(self):
        """功能：验证浓度和距离增加时透射下降；入参无；返回无。"""
        for values in ([self.call(concentration=c).transmission for c in [0,1,5,10,20]],
                       [self.call(distance=d).transmission for d in [1,5,10,20,30]]):
            self.assertTrue(all(a>b for a,b in zip(values,values[1:])))

    def test_threshold_boundary(self):
        """功能：验证阈值两侧和等号规则；入参无；返回无。"""
        cfg=replace(self.cfg,detection_ratio_threshold=math.exp(-1.))
        self.assertTrue(self.call(config=cfg).valid)
        result=self.call(distance=5.000001,config=cfg)
        self.assertFalse(result.valid)
        self.assertIsNone(result.observed_range_m)
        self.assertTrue(self.call(distance=4.999999,config=cfg).valid)

    def test_piecewise_linear_integral(self):
        """功能：独立验证等长0/20浓度与均值10的光学厚度；入参无；返回无。"""
        # 两段各2.5m，手算往返tau=2*0.01*(0*2.5+20*2.5)=1。
        self.assertEqual(self.call(distance=5,concentration=10).optical_depth,1.)

    def test_invalid_input(self):
        """功能：非法数字、类型与模式必须报错；入参无；返回无。"""
        for distance in [0,-1,math.nan,math.inf,True]:
            with self.subTest(distance=distance), self.assertRaises(ValueError):self.call(distance=distance)
        for concentration in [-1,math.nan,math.inf,False]:
            with self.subTest(concentration=concentration), self.assertRaises(ValueError):self.call(concentration=concentration)
        with self.assertRaises(ValueError):self.call(mode='unknown')

    def test_domain_and_invalid_configuration(self):
        """功能：禁止静默外推及非法参数；入参无；返回无。"""
        for kwargs in [dict(distance=30.01),dict(concentration=20.01)]:
            with self.assertRaises(ValueError):self.call(**kwargs)
        for kwargs in [dict(detection_ratio_threshold=0),dict(path_multiplier=0),dict(noise_sigma_m=-1),dict(extinction_per_mg_m3_m_inv=-1)]:
            with self.assertRaises(ValueError):replace(self.cfg,**kwargs)

    def test_synthetic_bias_and_no_return(self):
        """功能：独立检查人工偏差符号和越界无回波；入参无；返回无。"""
        self.assertAlmostEqual(self.call(config=replace(self.cfg,bias_m=-.1)).observed_range_m,4.9)
        self.assertIsNone(self.call(config=replace(self.cfg,bias_m=-6.)).observed_range_m)

    def test_noise_reproducibility(self):
        """功能：随机源逐运行共享且固定种子复现；入参无；返回无。"""
        cfg=replace(self.cfg,noise_sigma_m=.005)
        sequences=[]
        for seed in [42,42,43]:
            rng=Random(seed)
            sequences.append([self.call(config=cfg,rng=rng).noise_m for _ in range(100)])
        self.assertEqual(sequences[0],sequences[1])
        self.assertNotEqual(sequences[0],sequences[2])
        self.assertGreater(len(set(sequences[0])),1)

    def test_noise_statistics(self):
        """功能：多种子检验人工高斯机制，不推断设备噪声；入参无；返回无。"""
        cfg=replace(self.cfg,noise_sigma_m=.005)
        for seed in [7,42,2026]:
            rng=Random(seed)
            samples=[self.call(config=cfg,rng=rng).noise_m for _ in range(10000)]
            mean=sum(samples)/len(samples)
            variance=sum((x-mean)**2 for x in samples)/(len(samples)-1)
            self.assertLess(abs(mean),5*.005/math.sqrt(len(samples)))
            self.assertLess(abs(math.sqrt(variance)-.005),.00025)

    def test_experiment_input_schema(self):
        """功能：拒绝空实验和错误单位；入参无；返回无。"""
        from run_fixed_distance import validate_input
        good=dict(raw_range_m=5.,truth_range_m=5.,dust_concentration=10.,dust_concentration_unit='mg/m3',sample_interval_s=.1,sample_count=100,seed=42,experiment_id='test')
        validate_input(good,self.cfg)
        for patch in [dict(sample_count=0),dict(sample_count=-1),dict(sample_count=True),dict(seed='42'),dict(dust_concentration_unit='g'),dict(truth_range_m=6.),dict(sample_interval_s=0)]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate_input({**good,**patch},self.cfg)

    def test_configuration_file_errors(self):
        """功能：拒绝破损配置、缺少参数对象和未知键；入参无；返回无。"""
        with TemporaryDirectory() as temporary:
            path=Path(temporary)/'model.json'
            for text,error in [('{',json.JSONDecodeError),('{}',KeyError),('{"parameters":{"unknown":1}}',TypeError)]:
                path.write_text(text,encoding='utf-8')
                with self.subTest(text=text),self.assertRaises(error):load_config(path)
        for value in [float('nan'),float('inf'),True]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                replace(self.cfg,noise_sigma_m=value)
        with self.assertRaises(ValueError):replace(self.cfg,detection_ratio_threshold=1.01)
        with self.assertRaises(ValueError):self.call(enabled=1)

    def test_default_configuration_threshold(self):
        """功能：独立核查实际配置的阈值两侧；入参无；返回无。"""
        config=load_config()
        critical=-math.log(.8)/(2*.00094846*20)
        self.assertTrue(self.call(distance=critical-1e-6,concentration=20,config=config).valid)
        self.assertFalse(self.call(distance=critical+1e-6,concentration=20,config=config).valid)

if __name__=='__main__':
    unittest.main(verbosity=2)
