"""全站仪粉尘v2适配；只处理标量观测，不依赖ROS或Gazebo。"""
import hashlib
import importlib.util
import json
import math
from pathlib import Path

MODEL_VERSION = 'dust_bias_api_v2_adapter_1.1'
ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('heading_dust_upstream_v2', ROOT/'upstream/dust_bias.py')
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
        self.model = upstream.DustBiasModel(str(ROOT/'upstream/calib_params_v2.json'))

    def measure(self, raw):
        """合成最终观测；输入内部原始角距；返回公开观测与诊断。"""
        cfg = self.config
        # 公开观测采用白名单，绝不转发理想斜距和理想坐标。
        fields = ['stamp_ns', 'frame_id', 'target_id', 'units', 'valid', 'noise', 'reason', 'hit',
                  'range_m', 'azimuth_rad', 'elevation_rad']
        obs = {k: raw[k] for k in fields}
        diag = {'stamp_ns': raw['stamp_ns'], 'enabled': cfg.get('enabled', False),
                'model_version': MODEL_VERSION, 'upstream_version': self.model.P['meta']['version'],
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
        """校验并调用原算法；输入内部观测与诊断字典；原位更新诊断，无返回值。"""
        cfg = self.config
        c, reason = concentration_at(cfg, raw['stamp_ns'])
        diag['concentration_mg_m3'] = c
        if reason:
            diag.update(valid=False, status='invalid', reason=reason, bias_m=None)
            return
        phi = cfg.get('phi')
        r = raw.get('ideal_range_m')
        if not isinstance(phi, list) or len(phi) != 8 or any(not finite(v) or v < 0 for v in phi):
            raise ValueError('非法粒径分数')
        if abs(sum(phi)-1) > 1e-8 or not finite(r) or r <= 0:
            raise ValueError('分数必须归一且距离必须合法；不静默归一化')
        source = cfg.get('psd_source')
        if not isinstance(source, dict) or source.get('kind') not in ['placeholder', 'example', 'literature', 'measured'] or not source.get('reference'):
            raise ValueError('必须记录PSD来源')
        flags = ['WAVELENGTH_PLACEHOLDER', 'DEVICE_TRANSFER_UNVERIFIED', 'PSD_'+source['kind'].upper()]
        if abs(r-self.model.R0) > 1e-9:
            flags.append('RANGE_SCALED')
        if any(c*p > b['c_max']+1e-9 for p, b in zip(phi, self.model.bins)):
            flags.append('C_OUT_OF_RANGE')
        policy = cfg.get('policy', {})
        rejected = (('RANGE_SCALED' in flags and not policy.get('allow_range_scaling', False)) or
                    ('C_OUT_OF_RANGE' in flags and not policy.get('allow_concentration_extrapolation', False)) or
                    (source['kind'] in ['example', 'placeholder'] and not policy.get('allow_unverified_psd', False)) or
                    not policy.get('allow_device_transfer', False))
        # 显式默认模式必须对应原包均匀占位数组，禁止暗中替换PSD。
        use_default = cfg.get('use_upstream_default_phi', False)
        if use_default and (source['kind'] != 'placeholder' or any(abs(v-0.125)>1e-12 for v in phi)):
            raise ValueError('原包默认PSD模式必须使用均匀占位分布')
        try:
            result = self.model.evaluate(c, r_true=r, phi=None if use_default else phi)
        except Exception as error:
            diag.update(valid=False, status='invalid', reason='DUST_MODEL_INVALID', bias_m=None,
                        flags=flags, error_type=type(error).__name__)
            return
        diag.update(status=result['status'], tau_single=float(result['tau_single']), flags=sorted(set(flags+result['flags'])),
                    domain_rejected=rejected)
        if result['status'] == 'no_lock':
            diag.update(valid=False, reason='DUST_NO_LOCK', bias_m=None)
        elif rejected:
            diag.update(valid=False, reason='DUST_OUT_OF_DOMAIN', bias_m=None)
        elif result['status'] not in ['ok', 'extrapolated'] or not all(math.isfinite(float(result[k])) for k in ['bias_m', 'tau_single', 'd_sim']):
            diag.update(valid=False, reason='DUST_MODEL_INVALID', bias_m=None)
        else:
            diag['bias_m'] = float(result['bias_m'])
