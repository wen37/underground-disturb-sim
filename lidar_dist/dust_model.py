# 扰动计算：measure()

"""可审计的LiDAR消光研究原型；设备和现场标定尚未完成。"""
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from random import Random

# 元数据与默认配置位于模块旁；模型不读取真值或个人主目录。
MODEL_NAME = 'incremental_extinction_research'
MODEL_VERSION = 'research-v1.0'
DATA_SOURCE = 'RESEARCH_PROTOTYPE_NOT_SENSOR_CALIBRATED'
MODEL_NOTE = '线性消光斜率借用文献；阈值为工程试验参数；距离偏差与随机噪声默认关闭。'
MOCK_BIAS_M = 0.02
CONFIG_PATH = Path(__file__).resolve().with_name('model_config.json')

@dataclass(frozen=True)
class ModelConfig:
    """功能：存储模型参数；入参为各配置字段；返回不可变配置对象。"""
    version: str = 'research-parameters-v1'
    extinction_per_mg_m3_m_inv: float = 0.00094846
    path_multiplier: float = 2.0
    detection_ratio_threshold: float = 0.8
    bias_m: float = 0.0
    noise_sigma_m: float = 0.0
    max_concentration_mg_m3: float = 20.0
    max_input_range_m: float = 30.0

    def __post_init__(self):
        """功能：拒绝非法配置；入参为对象字段；返回无。"""
        values = [self.extinction_per_mg_m3_m_inv, self.path_multiplier,
                  self.detection_ratio_threshold, self.bias_m, self.noise_sigma_m,
                  self.max_concentration_mg_m3, self.max_input_range_m]
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
            raise ValueError('模型参数必须为有限实数')
        if self.extinction_per_mg_m3_m_inv < 0 or self.path_multiplier <= 0:
            raise ValueError('消光系数不得为负，路径倍数必须为正')
        if not 0 < self.detection_ratio_threshold <= 1:
            raise ValueError('检测比值阈值必须在(0,1]')
        if self.noise_sigma_m < 0 or self.max_concentration_mg_m3 <= 0 or self.max_input_range_m <= 0:
            raise ValueError('噪声标准差非负，配置有效域上限为正')
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError('参数版本不能为空')

@dataclass(frozen=True)
class Measurement:
    """功能：表示一次测量及诊断；入参为结果字段；返回不可变结果对象。"""
    observed_range_m: float | None
    valid: bool
    state: str
    transmission: float = 1.0
    optical_depth: float = 0.0
    bias_m: float = 0.0
    noise_m: float = 0.0

def load_config(path=None):
    """功能：读取严格参数配置；入参为可选JSON路径；返回ModelConfig。"""
    data = json.loads(Path(path or CONFIG_PATH).read_text(encoding='utf-8'))
    return ModelConfig(**data['parameters'])

def model_parameters(config=None):
    """功能：导出实际使用参数；入参为可选配置；返回可序列化字典。"""
    cfg = config or load_config()
    return {**asdict(cfg), 'mock_bias_m': MOCK_BIAS_M, 'note': MODEL_NOTE}

def measure(*, raw_range_m, concentration_mg_m3, enabled, rng: Random,
            mode='research', config=None):
    """功能：计算单束研究观测；入参为距离、浓度、开关、随机源、模式和配置；返回Measurement。"""
    # 所有模式都检查输入；无回波原始输入应由调用方保留，不能伪装成有限距离。
    for value, name in [(raw_range_m, '距离'), (concentration_mg_m3, '浓度')]:
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(name + '必须为有限实数')
    if raw_range_m <= 0 or concentration_mg_m3 < 0 or type(enabled) is not bool:
        raise ValueError('距离为正，浓度非负，enabled为布尔值')
    if mode not in ('baseline', 'mock', 'research'):
        raise ValueError('未知模型模式')
    if not enabled or mode == 'baseline':
        return Measurement(raw_range_m, True, 'BYPASS')
    if mode == 'mock':
        return Measurement(raw_range_m + MOCK_BIAS_M, True, 'MOCK_FIXED_BIAS', bias_m=MOCK_BIAS_M)
    cfg = config or load_config()
    if concentration_mg_m3 > cfg.max_concentration_mg_m3 or raw_range_m > cfg.max_input_range_m:
        raise ValueError('输入超出本研究配置声明的有效域，禁止静默外推')
    # 相对无尘基线的消光积分；此处的透射比例不是回波存活概率。
    optical_depth = cfg.path_multiplier * cfg.extinction_per_mg_m3_m_inv * concentration_mg_m3 * raw_range_m
    transmission = math.exp(-optical_depth)
    if transmission < cfg.detection_ratio_threshold:
        return Measurement(None, False, 'RESEARCH_BELOW_THRESHOLD', transmission, optical_depth)
    # 人工偏差和噪声只供机制测试；默认均关闭，未采用论文有争议的相位校正。
    noise = rng.gauss(0.0, cfg.noise_sigma_m) if cfg.noise_sigma_m else 0.0
    observed = raw_range_m + cfg.bias_m + noise
    if not math.isfinite(observed) or observed <= 0 or observed > cfg.max_input_range_m:
        return Measurement(None, False, 'RESEARCH_OUT_OF_RANGE', transmission, optical_depth, cfg.bias_m, noise)
    return Measurement(observed, True, 'RESEARCH_VALID', transmission, optical_depth, cfg.bias_m, noise)
