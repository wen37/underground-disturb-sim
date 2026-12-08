"""师弟相位偏差模型的距离专用适配器；不注入丢点。"""
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL_NAME = 'peer_phase_distance_only'
MODEL_VERSION = 'lidar_dist_v1.0'
DATA_SOURCE = 'PEER_FIT_NOT_INDEPENDENTLY_CALIBRATED'
MOCK_BIAS_M = 0.02


@dataclass(frozen=True)
class Measurement:
    """功能：保存单束结果；入参为距离与诊断字段；返回不可变对象。"""
    observed_range_m: float | None
    valid: bool
    state: str
    transmission: float = 1.0
    optical_depth: float = 0.0
    bias_m: float = 0.0
    noise_m: float = 0.0


@dataclass(frozen=True)
class ModelConfig:
    """功能：保存版本配置；入参为粒径档和输入范围；返回不可变对象。"""
    bin_label: str = ''
    max_concentration_mg_m3: float = 810.0
    max_input_range_m: float = 30.0

    def __post_init__(self):
        """功能：检查配置有效性；入参为对象字段；返回无。"""
        for value in (self.max_concentration_mg_m3, self.max_input_range_m):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError('配置上限必须为有限正数')
        if self.max_concentration_mg_m3 > 810 or not isinstance(self.bin_label, str):
            raise ValueError('浓度上限不可超过交接范围，粒径档必须是字符串')


@lru_cache(maxsize=16)
def peer_model(bin_label=''):
    """功能：加载并缓存原始模型；入参为粒径档；返回师弟模型对象。"""
    spec = importlib.util.spec_from_file_location('lidar_v1_peer', ROOT / 'upstream/dust_error.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    model = module.DustErrorModel(params_path=str(ROOT / 'upstream/dust_params.json'),
        bin_label=bin_label or None, seed=42)
    if bin_label and bin_label not in model.P['phase']['per_bin']:
        raise ValueError('未知粒径档，不允许静默回退')
    return model


def load_config(path=None):
    """功能：读取版本配置；入参为可选JSON路径；返回配置对象。"""
    config = ModelConfig(**json.loads(Path(path or ROOT / 'model_config.json').read_text(encoding='utf-8'))['parameters'])
    peer_model(config.bin_label)
    return config


def model_parameters(config=None):
    """功能：导出实际参数与来源；入参为可选配置；返回快照字典。"""
    cfg = config or load_config()
    model = peer_model(cfg.bin_label)
    phase = model.P['phase']['per_bin'][cfg.bin_label] if cfg.bin_label else model.P['phase']['global']
    return dict(model_kind=MODEL_NAME, version=MODEL_VERSION, bin_label=cfg.bin_label,
        phase_b=phase['b'], phase_p=phase['p'], phase_fit_range_mg_m3=phase['c_range'],
        max_concentration_mg_m3=cfg.max_concentration_mg_m3, max_input_range_m=cfg.max_input_range_m,
        noise_sigma_m=0.0, bias_m=0.0, dropout_enabled=False,
        extinction_per_mg_m3_m_inv=model.kappa, path_multiplier=2.0,
        detection_ratio_threshold=0.0, mock_bias_m=MOCK_BIAS_M,
        upstream_hashes={name: hashlib.sha256((ROOT / 'upstream' / name).read_bytes()).hexdigest()
            for name in ['dust_error.py', 'dust_params.json']},
        note='仅距离偏差；透射率仅作诊断，不决定有效性；浓度低于拟合范围属于外推；不裁剪输出到30米')


def measure(*, raw_range_m, concentration_mg_m3, enabled, rng, mode='research', config=None):
    """功能：注入单束距离偏差；入参为距离、浓度、开关、兼容随机源、模式和配置；返回Measurement。"""
    # 原始无效回波由场景调用方保留，不能把它们变成有效点。
    for value in (raw_range_m, concentration_mg_m3):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError('距离与浓度必须为有限实数')
    if raw_range_m <= 0 or concentration_mg_m3 < 0 or type(enabled) is not bool:
        raise ValueError('距离必须为正，浓度非负，开关为布尔值')
    if mode not in ('baseline', 'mock', 'research'):
        raise ValueError('未知模式')
    if not enabled or mode == 'baseline':
        return Measurement(raw_range_m, True, 'BYPASS')
    if mode == 'mock':
        return Measurement(raw_range_m + MOCK_BIAS_M, True, 'MOCK_FIXED_BIAS', bias_m=MOCK_BIAS_M)
    cfg = config or load_config()
    if raw_range_m > cfg.max_input_range_m or concentration_mg_m3 > cfg.max_concentration_mg_m3:
        raise ValueError('输入超出版本配置范围，不进行静默截断')
    # 调用师弟原始相对偏差函数；不调用包含随机丢点的inject_scan。
    model = peer_model(cfg.bin_label)
    q = model.phase_rel(concentration_mg_m3)
    bias = raw_range_m * q
    tau = 2.0 * model.beta(concentration_mg_m3) * raw_range_m
    return Measurement(raw_range_m * (1.0 + q), True, 'RESEARCH_VALID',
        math.exp(-tau), tau, bias, 0.0)
