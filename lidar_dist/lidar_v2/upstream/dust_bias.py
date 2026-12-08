# -*- coding: utf-8 -*-
"""煤尘测距偏差接口（图 6 浓度标尺 v2，分档叠加版）。

用途：给定同学 A 仿真尘场的总浓度（可选真值距离），输出全站仪测距偏差。
纯 numpy 实现，无 ROS/Gazebo 依赖。

与 dust_handoff v1（激光扫描注入包）的区别：
  v1 = 仪器总浓度口径 + 乘性偏置 b·c^p + 衰减丢点，面向逐束 LaserScan；
  本包 = 分档悬浮浓度口径 + 加性修正量叠加，面向单点全站仪打棱镜。
  两包浓度口径不同，禁止混用。

核心调用::

    from dust_bias import DustBiasModel
    m = DustBiasModel()
    res = m.evaluate(c_total=200.0, r_true=40.0)   # 返回 dict
    res2 = m.quick_bias(c_total=200.0, r_true=40.0)  # 只要偏差（失锁返回 NaN）
"""
import json
import os
import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_PARAMS = os.path.join(_HERE, "calib_params_v2.json")


class DustBiasModel:
    """分档叠加的煤尘测距偏差模型。

    参数单源：calib_params_v2.json（版本、口径红线、假设清单都在里面）。
    """

    def __init__(self, params_path=_DEFAULT_PARAMS):
        with open(params_path, encoding="utf-8") as f:
            self.P = json.load(f)
        self.bins = self.P["bins"]
        self.R0 = float(self.P["meta"]["ref_distance_m"])
        self.tau_lock = float(self.P["limits"]["tau_single_lock"])
        n = len(self.bins)
        self.phi_default = np.full(n, 1.0 / n)   # 占位：均匀分配
        self.phi_is_placeholder = True

    # ---------- 分档响应函数 ----------
    @staticmethod
    def _bin_delta_mm(b, x):
        """单档修正量（mm），x = c_d / 100 mg/m³。全部过零点。"""
        fam = b["family"]
        if fam == "linear":
            return float(b["a1"]) * x
        if fam == "quad":
            return float(b["a2"]) * x * x
        if fam == "power":
            return float(b["A"]) * np.power(np.maximum(x, 0.0), float(b["q"]))
        raise ValueError("未知函数族: %s" % fam)

    # ---------- 主接口 ----------
    def evaluate(self, c_total, r_true=None, phi=None):
        """输入总浓度得到拟合偏差。

        参数
        ----
        c_total : float 或数组
            尘场总悬浮质量浓度 (mg/m³)。她发布什么就传什么。
        r_true : float, 可选
            全站仪到棱镜的真值距离 (m)。给出时做距离缩放与失锁判据；
            不给时输出 8.149 m 参考距离下的修正量。
        phi : 长度 8 的数组, 可选
            各粒径档的悬浮质量分数（和为 1）。不给则用均匀 1/8 占位，
            并在 flags 里打 PHI_PLACEHOLDER。

        返回 dict（标量输入返回标量字段，数组输入返回同长数组）：
          status        "ok" / "no_lock" / "extrapolated"（无距离输入时无 no_lock）
          bias_m        仪器读数偏差（m），负值 = 粉尘使读数偏短；失锁处为 NaN
          delta_mm_R0   8.149 m 参考距离下的应加修正量（mm，正值）
          delta_mm_R    r_true 处的应加修正量（mm）；r_true 未给则为 None
          d_sim         建议注入的仿真读数 = r_true + bias_m；未给 r_true 则为 None
          tau_single    单程光学厚度 Σ K_d·c_d·R/R0
          flags         全局标志列表
        """
        P = self.P
        c = np.asarray(c_total, dtype=float)
        scalar = (c.ndim == 0)
        c = np.atleast_1d(c).astype(float)
        if not np.all(np.isfinite(c)) or np.any(c < 0):
            raise ValueError("c_total 必须为非负有限数")

        if phi is None:
            phi = self.phi_default.copy()
            phi_placeholder = True
        else:
            phi_placeholder = False
            phi = np.asarray(phi, dtype=float)
            if phi.shape != (len(self.bins),):
                raise ValueError("phi 必须是长度 %d 的数组" % len(self.bins))
        s = float(phi.sum())
        phi_normalized = abs(s - 1.0) > 1e-6
        if phi_normalized:
            phi = phi / s

        delta_R0 = np.zeros(c.shape)
        tau_at_R0 = np.zeros(c.shape)      # 8.149 m 路径上的单程光学厚度
        oor = np.zeros(c.shape, dtype=bool)
        for i, b in enumerate(self.bins):
            c_d = phi[i] * c
            delta_R0 += self._bin_delta_mm(b, c_d / 100.0)
            tau_at_R0 += float(b["K_d"]) * c_d
            oor |= c_d > float(b["c_max"]) + 1e-9

        flags = []
        if phi_placeholder:
            flags.append("PHI_PLACEHOLDER")
        if phi_normalized:
            flags.append("PHI_NORMALIZED")
        flags.append("WAVELENGTH_PLACEHOLDER")   # 685.7 nm 标定，未按全站仪波长修正

        if r_true is None:
            status = np.where(oor, "extrapolated", "ok").astype(object)
            out = dict(status=status, bias_m=np.full(c.shape, np.nan),
                       delta_mm_R0=delta_R0, delta_mm_R=None, d_sim=None,
                       tau_single=tau_at_R0, flags=flags)
            return self._squeeze(out, scalar, c.shape)

        rt = float(r_true)
        if not np.isfinite(rt) or rt <= 0:
            raise ValueError("r_true 必须为正有限数")
        scale = rt / self.R0
        delta_R = delta_R0 * scale
        tau_single = tau_at_R0 * scale
        bias_m = -delta_R / 1000.0
        no_lock = tau_single > self.tau_lock

        status = np.where(no_lock, "no_lock",
                          np.where(oor, "extrapolated", "ok")).astype(object)
        bias_out = np.where(no_lock, np.nan, bias_m)
        d_sim = rt + bias_out

        if phi_placeholder or phi_normalized:
            pass
        if np.any(oor):
            flags.append("C_OUT_OF_RANGE")       # 某档浓度超出标定包络，外推使用
        if abs(rt - self.R0) > 1e-9:
            flags.append("RANGE_SCALED")         # 距离缩放外推（R != 8.149 m）
        if np.any(no_lock):
            flags.append("NO_LOCK")

        out = dict(status=status, bias_m=bias_out, delta_mm_R0=delta_R0,
                   delta_mm_R=delta_R, d_sim=d_sim, tau_single=tau_single,
                   flags=flags)
        return self._squeeze(out, scalar, c.shape)

    def quick_bias(self, c_total, r_true, phi=None):
        """只返回仪器读数偏差 (m)；失锁返回 NaN。给 A 的最简调用。"""
        res = self.evaluate(c_total, r_true=r_true, phi=phi)
        return res["bias_m"]

    # ---------- 内部 ----------
    @staticmethod
    def _squeeze(out, scalar, shape):
        if not scalar:
            return out
        res = {}
        for k, v in out.items():
            if isinstance(v, np.ndarray):
                res[k] = v[0] if v.ndim else v
            elif isinstance(v, list):
                res[k] = v
            else:
                res[k] = v
        res["status"] = str(out["status"][0]) if hasattr(out["status"], "__getitem__") else out["status"]
        return res


if __name__ == "__main__":
    m = DustBiasModel()
    for c in (50.0, 200.0, 500.0):
        r = m.evaluate(c, r_true=30.0)
        print("c=%5.0f mg/m3  R=30 m -> status=%s  bias=%+.4f m  tau=%.2f  flags=%s"
              % (c, r["status"], r["bias_m"], r["tau_single"], r["flags"]))
