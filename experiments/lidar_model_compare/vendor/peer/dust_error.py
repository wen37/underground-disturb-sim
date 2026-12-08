# -*- coding: utf-8 -*-
"""煤尘测距误差注入与修正核心库（纯 numpy，无 ROS 依赖，Windows/Linux 通用）。

模型三支效应：
  1) 衰减丢点    τ_rt = 2·β·R（往返），β = κ·c，存活概率 p = exp(-τ_rt)
  2) 相位漂移    相对波长漂移 r-1 = b·c^p → 测距乘性偏置：R_meas = R·(1+r-1)
  3) 修正值      R_corr = R_meas/(1+r-1)；每束输出模型预测偏差 q/(1+q)·R_meas

浓度口径：仪器口径（尘浓度计）mg/m³，标定范围 79~1313，接口上限 810（论文 Fig.6 最大值）。
NaN/Inf 语义：被粉尘吞掉的回波写 NaN；Inf 保留给"无目标"。
非均匀尘场：调用方可直接传 path_tau（每束往返光学厚度，由沿光线分段积分 Σβ_i·ℓ_i·2 得到），
            此时 β(c) 不再使用。
"""
import json
import os
import numpy as np

_DEFAULT_PARAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dust_params.json')


class DustErrorModel:
    def __init__(self, params_path=_DEFAULT_PARAMS, bin_label=None, seed=None):
        """bin_label: 指定粒径档用该档相位参数（拟合更优）；None 用全局参数。"""
        with open(params_path, encoding='utf-8') as f:
            self.P = json.load(f)
        self.kappa = float(self.P['kappa']['value'])
        self.cap = float(self.P['limits']['c_cap_mgm3'])
        self.bin_label = bin_label
        self.rng = np.random.default_rng(seed)

    # ---------- 物理量 ----------
    def beta(self, c_mgm3):
        """体积消光系数 β (1/m)；浓度自动截断到标定上限。"""
        return self.kappa * min(float(c_mgm3), self.cap)

    def phase_rel(self, c_mgm3):
        """相对波长漂移 r-1 = b·c^p（无量纲）。"""
        ph = self.P['phase']['per_bin'].get(self.bin_label) if self.bin_label else None
        if ph is None:
            ph = self.P['phase']['global']
        return float(ph['b']) * max(float(c_mgm3), 1e-9) ** float(ph['p'])

    # ---------- 注入 ----------
    def inject_scan(self, ranges, c_mgm3, path_tau=None, rng=None):
        """
        ranges   : 1D np.array，理想测距 (m)；Inf/NaN = 无目标
        c_mgm3   : 仪器口径质量浓度 (mg/m³)
        path_tau : 可选，每束往返光学厚度（非均匀尘场时由调用方路径积分给出）
        返回 dict：
          ranges     扰动后测距（丢点与无目标处均为 NaN）
          drop_mask  bool 数组，True = 本束被粉尘吞掉
          correction 每束模型预测偏差 (m) = q/(1+q)·R_meas，供补偿算法使用
          tau        每束往返光学厚度
          c_used     截断后实际使用的浓度；capped 是否触发截断
        """
        rng = self.rng if rng is None else rng
        R = np.asarray(ranges, dtype=float)
        c_raw = float(c_mgm3)
        c = min(c_raw, self.cap)
        valid = np.isfinite(R) & (R > 0)
        if path_tau is None:
            tau = 2.0 * self.beta(c) * np.where(valid, R, 0.0)
        else:
            tau = np.asarray(path_tau, dtype=float)
        q = self.phase_rel(c)
        alive = valid & (rng.random(R.shape) < np.exp(-tau))
        out = np.where(alive, R * (1.0 + q), np.nan)
        corr = np.where(alive, q / (1.0 + q) * np.where(alive, R * (1.0 + q), 0.0), 0.0)
        return dict(ranges=out, drop_mask=~alive, correction=corr, tau=tau,
                    c_used=c, capped=bool(c_raw > self.cap))

    # ---------- 参考修正实现 ----------
    def correct_scan(self, ranges_meas, c_mgm3):
        """R_corr = R_meas/(1+r-1)。这是确定性偏置的精确逆；补偿算法可替换本函数做在线估计。"""
        R = np.asarray(ranges_meas, dtype=float)
        q = self.phase_rel(min(float(c_mgm3), self.cap))
        return np.where(np.isfinite(R), R / (1.0 + q), R)
