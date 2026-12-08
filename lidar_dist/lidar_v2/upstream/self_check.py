# -*- coding: utf-8 -*-
"""自检：复算 docx 各档回代表值，并核对失锁/包络逻辑。

用 one-hot phi 把全部质量放进单档，即可与 docx 表中的"本档回代 mm"逐点对照。
全部通过时打印 PASS 清单并以 0 退出。
"""
import numpy as np
from dust_bias import DustBiasModel

# (bin_idx, c_mgm3, docx表值mm)
CASES = [
    (0, 36.4, 0.019), (0, 127.6, 0.234), (0, 218.5, 0.687), (0, 301.4, 1.307),
    (0, 372.7, 1.998), (0, 523.4, 3.940),                       # <20 仅二次项
    (1, 45.9, 0.326), (1, 230.2, 1.634), (1, 560.2, 3.977),     # 20-45 线性
    (2, 42.7, 0.432), (2, 145.8, 1.474), (2, 297.5, 3.007),     # 45-60 线性
    (3, 24.0, 0.174), (3, 113.2, 1.286), (3, 278.2, 4.104),     # 60-90 幂律
    (4, 28.3, 0.095), (4, 97.7, 1.129), (4, 139.9, 2.315),      # 90-125 仅二次项
    (5, 15.0, 0.228), (5, 97.7, 1.493), (5, 191.2, 2.921),      # 125-150 线性
    (6, 15.5, 0.430), (6, 56.1, 1.559), (6, 74.2, 2.063),       # 150-180 线性
    (7, 3.2, 0.056), (7, 11.2, 0.406), (7, 31.0, 2.035),        # 212-250 幂律
]


def main():
    m = DustBiasModel()
    n_pass = n_fail = 0
    for idx, c, expect in CASES:
        phi = np.zeros(8)
        phi[idx] = 1.0
        r = m.evaluate(c, r_true=m.R0, phi=phi)
        got = abs(r["bias_m"]) * 1000.0
        ok = abs(got - expect) < 0.02
        n_pass += ok
        n_fail += not ok
        print("%s bin=%-7s c=%6.1f -> %7.3f mm (docx %7.3f)"
              % ("PASS" if ok else "FAIL", m.bins[idx]["label"], c, got, expect))

    # 失锁判据：粗尘占比高 + 远距离应 no_lock
    phi_coarse = np.zeros(8); phi_coarse[7] = 1.0
    r = m.evaluate(200.0, r_true=60.0, phi=phi_coarse)
    ok = (r["status"] == "no_lock") and np.isnan(r["bias_m"])
    print("%s 失锁判据: c=200 粗尘 R=60 -> status=%s bias=%s"
          % ("PASS" if ok else "FAIL", r["status"], r["bias_m"]))
    n_pass += ok; n_fail += not ok

    # 包络标志：单档超 c_max 且远超失锁阈值，no_lock 优先、同时带 C_OUT_OF_RANGE
    r = m.evaluate(200.0, r_true=m.R0, phi=phi_coarse)
    ok = (r["status"] == "no_lock"
          and "C_OUT_OF_RANGE" in r["flags"] and "NO_LOCK" in r["flags"])
    print("%s 包络标志: c=200 粗尘 R0 -> status=%s flags=%s"
          % ("PASS" if ok else "FAIL", r["status"], r["flags"]))
    n_pass += ok; n_fail += not ok

    # c=0 透传
    r = m.evaluate(0.0, r_true=30.0)
    ok = abs(r["bias_m"]) < 1e-15 and r["status"] == "ok"
    print("%s 零浓度透传: bias=%s status=%s"
          % ("PASS" if ok else "FAIL", r["bias_m"], r["status"]))
    n_pass += ok; n_fail += not ok

    # 占位 phi 标志
    r = m.evaluate(100.0, r_true=30.0)
    ok = "PHI_PLACEHOLDER" in r["flags"] and "WAVELENGTH_PLACEHOLDER" in r["flags"]
    print("%s 占位标志: flags=%s" % ("PASS" if ok else "FAIL", r["flags"]))
    n_pass += ok; n_fail += not ok

    print("\n%d PASS / %d FAIL" % (n_pass, n_fail))
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
