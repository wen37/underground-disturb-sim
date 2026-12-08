"""全站仪粉尘v3适配；只处理标量观测，不依赖ROS或Gazebo。"""
import hashlib
import importlib.util
import json
import math
from pathlib import Path

MODEL_VERSION = 'dust_error_v3_adapter_1.0'
ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('heading_dust_upstream_v3', ROOT/'upstream/dust_error_model.py')
upstream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upstream)


def load_config(path):
    """加载配置并记录精确来源；输入JSON路径；返回配置字典。"""
    path = Path(path)
    config = json.loads(path.read_text())
    config['config_source'] = path.name
    config['config_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    return config


def finite(value):
    """判定非布尔有限实数；输入值；返回布尔值。"""
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def clean(value):
    """将非有限诊断值转换为空；输入任意嵌套值；返回严格JSON兼容值。"""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def concentration_at(config, ns):
    """按观测仿真时间取浓度；输入配置和纳秒；返回浓度、原因。"""
    t = ns/1e9
    if config.get('valid_until_s') is not None and t >= config['valid_until_s']:
        return None, 'DUST_INPUT_MISSING'
    mode = config.get('concentration_mode')
    if mode == 'fixed':
        c = config.get('concentration_mg_m3')
    elif mode == 'sequence':
        segments = config.get('segments', [])
        matches = [s for s in segments if s['start_s'] <= t < s['end_s']]
        if not matches:
            return None, 'DUST_INPUT_MISSING'
        if len(matches) != 1:
            return None, 'DUST_INPUT_INVALID'
        c = matches[0].get('concentration_mg_m3')
    else:
        return None, 'DUST_INPUT_INVALID'
    if c is None:
        return None, 'DUST_INPUT_MISSING'
    return (c, '') if finite(c) and c >= 0 else (c, 'DUST_INPUT_INVALID')


class DustAdapter:
    """严格输入校验和失效转换；原始算法保持不变。"""
    def __init__(self, config):
        """创建适配器；输入配置；返回实例。"""
        self.config = config
        # 固定粒径谱和标定表来自原交接包。
        self.model = upstream

    def measure(self, raw):
        """合成最终观测；输入内部原始角距；返回公开观测与诊断。"""
        cfg = self.config
        # 公开观测采用白名单，绝不转发理想斜距和理想坐标。
        fields = ['stamp_ns', 'frame_id', 'target_id', 'units', 'valid', 'noise', 'reason', 'hit',
                  'range_m', 'azimuth_rad', 'elevation_rad']
        obs = {k: raw[k] for k in fields}
        diag = {'stamp_ns': raw['stamp_ns'], 'enabled': cfg.get('enabled', False),
                'model_version': MODEL_VERSION, 'upstream_version': 'handoff_20261127',
                'config_source': cfg.get('config_source', 'in_memory'), 'config_sha256': cfg.get('config_sha256'),
                'concentration_mg_m3': None, 'concentration_stamp_ns': raw['stamp_ns'],
                'concentration_mode': cfg.get('concentration_mode'), 'phi': cfg.get('phi'),
                'psd_source': cfg.get('psd_source'), 'bias_m': 0.0, 'tau_single': None,
                'flags': [], 'status': 'disabled', 'reason': '', 'valid': True}
        if diag['enabled']:
            try:
                self.evaluate(raw, diag)
            except (ValueError, TypeError, KeyError, OverflowError, ArithmeticError):
                diag.update(valid=False, status='invalid', reason='DUST_INPUT_INVALID', bias_m=None)
            except Exception as error:
                diag.update(valid=False, status='invalid', reason='DUST_MODEL_INVALID', bias_m=None,
                            error_type=type(error).__name__)
        # 实体遮挡优先，同时保留粉尘诊断用于解释复合失效。
        if raw['valid'] and not diag['valid']:
            obs.update(valid=False, reason=diag['reason'])
        if obs['valid'] and diag['enabled']:
            observed = raw['range_m'] + diag['bias_m']
            if not finite(observed) or observed <= 0:
                obs.update(valid=False, reason='DUST_MODEL_INVALID')
                diag.update(valid=False, reason='DUST_MODEL_INVALID')
            else:
                obs['range_m'] = observed
        if not obs['valid']:
            for key in ['range_m', 'azimuth_rad', 'elevation_rad']:
                obs[key] = None
        diag['observation_valid'], diag['observation_reason'] = obs['valid'], obs['reason']
        diag = clean(diag)
        obs['dust'] = diag
        return obs, diag

    def evaluate(self, raw, diag):
        """校验并计算经验偏差；输入原始观测和诊断；原位更新，无返回值。"""
        c, reason = concentration_at(self.config, raw['stamp_ns'])
        diag['concentration_mg_m3'] = c
        if reason:
            diag.update(valid=False, status='invalid', reason=reason, bias_m=None)
            return
        r = raw.get('ideal_range_m')
        if not finite(r) or r <= 0:
            raise ValueError('距离必须为有限正数')
        if raw.get('valid') and not all(finite(raw.get(k)) for k in
                ['range_m', 'azimuth_rad', 'elevation_rad']):
            raise ValueError('有效观测必须包含有限角距')
        flags = ['EMPIRICAL_MIXTURE', 'DEVICE_TRANSFER_UNVERIFIED', 'FIXED_LITERATURE_PSD',
                 'NO_INTENSITY_OR_LOCK_MODEL']
        if abs(r - 8.149) > 1e-9:
            flags.append('RANGE_SCALED')
        # 不接受旧版可变粒径配置，避免静默使用错误的模型参数。
        if 'phi' in self.config:
            raise ValueError('v3采用固定粒径谱，不接受v2的phi配置')
        policy = self.config.get('policy', {})
        if c > 0 and (not policy.get('allow_device_transfer', False) or
                ('RANGE_SCALED' in flags and not policy.get('allow_range_scaling', False))):
            diag.update(valid=False, status='invalid', reason='DUST_OUT_OF_DOMAIN',
                        bias_m=None, flags=flags)
            return
        # 对标定缺失和上界显式判定，保留唯一声明的未拟合档。
        for name, fraction in self.model.PSD.items():
            if name == '180-212':
                continue
            points = self.model.CAL.get(name)
            if not points or name not in self.model.MODELS:
                raise ValueError('缺少标定或模型')
            if c * fraction > points[-1][0]:
                diag.update(valid=False, status='invalid', reason='DUST_OUT_OF_DOMAIN',
                            bias_m=None, flags=flags + ['C_OUT_OF_RANGE'])
                return
            if 0 < c * fraction < points[0][0]:
                flags.append('LOW_CONCENTRATION_EXTENDED')
        bias = self.model.distance_bias_m(c, r)
        if not finite(bias):
            raise ValueError('模型输出非有限偏差')
        diag.update(bias_m=bias, status='ok', flags=sorted(set(flags)),
                    psd_source={'kind': 'literature', 'reference': 'upstream/model_metadata.json'})
