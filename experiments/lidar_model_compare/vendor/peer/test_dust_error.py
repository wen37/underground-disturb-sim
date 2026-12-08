# -*- coding: utf-8 -*-
"""dust_error.py 自检：解析解逐项核对。全部 PASS 即可在 VM 上直接使用。"""
import numpy as np
from dust_error import DustErrorModel

P = 0
F = 0


def check(name, cond):
    global P, F
    print(('PASS ' if cond else 'FAIL ') + name)
    P, F = P + int(cond), F + int(not cond)


m = DustErrorModel(seed=42)

# 1. β 线性 + 截断
check('beta 线性: beta(200)=2*beta(100)',
      abs(m.beta(200.0) - 2 * m.beta(100.0)) < 1e-15)
check('beta 截断: beta(2000)==beta(810)', m.beta(2000.0) == m.beta(810.0))

# 2. 相位偏置为精确乘性（存活束逐束核对解析解）
q = m.phase_rel(200.0)
R = np.linspace(1.0, 30.0, 200)
res = m.inject_scan(R, 200.0)
alive = ~res['drop_mask']
check('乘性偏置: R_out = R*(1+q) 逐束成立',
      np.allclose(res['ranges'][alive] / (1.0 + q), R[alive], rtol=0, atol=1e-12))
print(f"     参考: c=200, q=r-1={q:.3e} → 30 m 处偏差 {q*30*1000:.2f} mm")

# 3. 修正闭环：correct_scan 是确定性偏置的精确逆
Rc = m.correct_scan(res['ranges'], 200.0)
check('修正闭环: 修正后与理想距离残差 < 1e-9 m',
      np.nanmax(np.abs(Rc[alive] - R[alive])) < 1e-9)

# 4. 丢点频率 vs 解析存活概率（大样本统计核对）
rng = np.random.default_rng(7)
N = 40000
Rb = np.full(N, 10.0)
res2 = m.inject_scan(Rb, 100.0, rng=rng)
tau = 2 * m.beta(100.0) * 10.0
p_ana = np.exp(-tau)
p_emp = 1.0 - res2['drop_mask'].mean()
sig = np.sqrt(p_ana * (1 - p_ana) / N)
check(f'丢点统计: 存活率 {p_emp:.4f} vs 解析 {p_ana:.4f}（±3σ 内）',
      abs(p_emp - p_ana) < 3 * sig)
print(f"     参考: c=100, R=10 m → τ_rt={tau:.3f}, 存活率 {p_ana:.3f}")

# 5. NaN 语义：丢点为 NaN，存活为有限值；无目标束永丢
R3 = np.array([5.0, np.inf, np.nan, 8.0, -1.0])
res3 = m.inject_scan(R3, 300.0)
check('NaN 语义: Inf/NaN/负距离束均被标记为丢点且输出 NaN',
      np.isnan(res3['ranges'][1]) and np.isnan(res3['ranges'][2])
      and res3['drop_mask'][1] and res3['drop_mask'][2] and res3['drop_mask'][4])

# 6. c=0 恒等透传（偏置为 1e-20 量级，非精确零）
res4 = m.inject_scan(np.array([3.0, 12.0, 25.0]), 0.0)
check('c=0 恒等: 无丢点、偏置 <1e-12、修正 <1e-12',
      bool(np.all(res4['drop_mask'] == False))
      and np.allclose(res4['ranges'], [3.0, 12.0, 25.0], rtol=0, atol=1e-12)
      and float(np.max(res4['correction'])) < 1e-12)

# 7. 截断标志与 correction 数值口径（correction = q·R_true = q/(1+q)·R_meas）
res5 = m.inject_scan(np.array([2.0]), 2000.0, rng=np.random.default_rng(0))
qc = m.phase_rel(810.0)
alive5 = not res5['drop_mask'][0]
exp_corr = qc * 2.0 if alive5 else 0.0
check('capped 标志 + correction = q/(1+q)·R_meas',
      res5['capped'] and abs(res5['correction'][0] - exp_corr) < 1e-15)

# 8. 非均匀尘场 path_tau 接口
tau_seg = np.array([0.5, 2.0])
res6 = m.inject_scan(np.array([10.0, 10.0]), 0.0, path_tau=tau_seg, rng=np.random.default_rng(1))
check('path_tau 接口: 显式 τ 覆盖 β(c) 路径', abs(res6['tau'][1] - 2.0) < 1e-15)

print(f"\n{P} PASS / {F} FAIL")
raise SystemExit(1 if F else 0)
