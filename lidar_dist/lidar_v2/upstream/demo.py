# -*- coding: utf-8 -*-
"""演示：同学 A 的典型调用方式。

场景：全站仪在巷道入口，掘进机在真值距离 R 处，尘场总浓度 c。
"""
from dust_bias import DustBiasModel

def main():
    m = DustBiasModel()

    # 细尘主导的悬浮粉尘（真实井下细颗粒占比高的情形）——示例值，非标定值
    phi_fine = [0.70, 0.15, 0.08, 0.04, 0.02, 0.006, 0.003, 0.001]

    print("== 场景 1：细尘主导 phi，R=40 m，扫浓度 ==")
    print("c(mg/m3)  status        bias(mm)   d_sim(m)   tau")
    for c in (20.0, 100.0, 300.0, 600.0):
        r = m.evaluate(c, r_true=40.0, phi=phi_fine)
        bias_mm = r["bias_m"] * 1000.0 if r["bias_m"] == r["bias_m"] else float("nan")
        print("%7.0f  %-12s  %+8.3f   %8.4f   %5.2f"
              % (c, r["status"], bias_mm, r["d_sim"], r["tau_single"]))

    print("\n== 场景 2：浓度固定 300，扫距离 ==")
    print("R(m)  status        bias(mm)   tau")
    for R in (10.0, 30.0, 60.0, 100.0):
        r = m.evaluate(300.0, r_true=R, phi=phi_fine)
        bias_mm = r["bias_m"] * 1000.0 if r["bias_m"] == r["bias_m"] else float("nan")
        print("%4.0f  %-12s  %+8.3f   %5.2f" % (R, r["status"], bias_mm, r["tau_single"]))

    print("\n== 场景 3：粗尘占主导（破碎/截割近场）==")
    phi_coarse = [0.2, 0.2, 0.2, 0.2, 0.1, 0.06, 0.03, 0.01]
    r = m.evaluate(500.0, r_true=50.0, phi=phi_coarse)
    print("c=500 R=50 -> status=%s tau=%.2f flags=%s"
          % (r["status"], r["tau_single"], r["flags"]))

    print("\n== 场景 4：批量（时间序列浓度，向量输入）==")
    import numpy as np
    c_seq = np.array([0.0, 50.0, 200.0, 800.0])
    r = m.evaluate(c_seq, r_true=40.0, phi=phi_fine)
    for c, s, b in zip(c_seq, r["status"], r["bias_m"]):
        print("c=%6.1f -> %-12s bias=%s" % (c, s, "NaN" if np.isnan(b) else "%+.4f m" % b))

    print("\n注意：flags 含 PHI_PLACEHOLDER 时 phi 为占位值；")
    print("WAVELENGTH_PLACEHOLDER 表示 685.7 nm 标定未按全站仪波长修正。")

if __name__ == "__main__":
    main()
