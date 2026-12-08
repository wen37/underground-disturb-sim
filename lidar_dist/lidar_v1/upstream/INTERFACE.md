# 煤尘测距误差注入包（dust_handoff）接口文档

版本 1.0 / 2026-11-15 / 面向 ROS 2 Humble + Ignition Gazebo (Fortress)

---

## 1. 定位与数据流

本包是**传感器后端的扰动/修正节点**，不是 Gazebo 插件。Ignition GPU Ray 只对三角网格求交，
粒子在渲染层不可见，因此注入发生在理想测距产出之后：Gazebo 照常发布干净扫描，本节点
按尘场浓度注入误差，并同步输出补偿算法所需的修正值。

```
Gazebo (Ignition)                        dust_error_node                        下游
────────────────────                     ────────────────────                   ─────────
/scan_ideal  (LaserScan, 理想测距) ────▶ ① 衰减丢点   τ=2βR, p=e^(-τ)
dust_concentration (Float32, mg/m³) ───▶ ② 相位漂移   R' = R·(1+b·c^p)
                                         ├─ /scan_dust       ──────────▶ SLAM / 感知
                                         ├─ /dust_drop_mask  ──────────▶ 可用性评估
                                         └─ /dust_correction ──────────▶ 补偿算法（可插拔）
```

**Gazebo 侧零改动**：不加 world 插件、不改传感器 SDF，只需要把 `/scan` 重映射成
`/scan_ideal` 接进来，并用一个发布器播浓度。

## 2. 快速开始

```bash
# 自检（无 ROS 依赖，numpy 即可）
python3 test_dust_error.py          # 期望 9 PASS / 0 FAIL

# 起节点（两个终端，均已 source /opt/ros/humble/setup.bash）
python3 dust_node.py --ros-args --params-file dust_config.yaml \
    -r /scan_ideal:=/scan           # 把 Gazebo 的扫描接进来

# 播一个恒定浓度（另一终端）
ros2 topic pub /dust_concentration std_msgs/msg/Float32 "{data: 200.0}" -r 1
```

## 3. 话题与参数接口

| 话题 | 类型 | 方向 | 语义 |
|---|---|---|---|
| `scan_ideal` | `sensor_msgs/LaserScan` | 订阅 | 理想测距 (m)，建议直接重映射 Gazebo 的 `/scan` |
| `dust_concentration` | `std_msgs/Float32` | 订阅 | 尘场浓度，**仪器口径 mg/m³**；未发布时用参数 `concentration` |
| `scan_dust` | `sensor_msgs/LaserScan` | 发布 | 扰动后测距；**被粉尘吞掉的束写 NaN**（不是 Inf，Inf 保留给"无目标"） |
| `dust_drop_mask` | `std_msgs/ByteMultiArray` | 发布 | 逐束丢点标志，1=丢点（与 scan_dust 等长） |
| `dust_correction` | `std_msgs/Float32MultiArray` | 发布 | 逐束模型预测偏差 (m) = q/(1+q)·R_meas，补偿算法的基准输入 |

节点参数（见 `dust_config.yaml`）：`params_file`、`bin_label`（粒径档相位参数，空=全局）、
`concentration`（静态回退）、`seed`（固定种子可让 bag 回放逐位复现）。

## 4. 模型与口径

三支效应（均在 `dust_error.py`）：

1. **衰减丢点**：β = κ·c，往返光学厚度 τ = 2βR，每束以 p = e^(−τ) 存活，否则置 NaN。
2. **相位漂移**（乘性偏置）：相对波长漂移 r−1 = b·c^p，测距读数 R' = R·(1+r−1)。
3. **修正值**：R_corr = R'/(1+r−1)，为确定性偏置的精确逆；`dust_correction` 话题输出
   等价的逐束偏差量。补偿算法可整体替换 `correct_scan` 做在线估计。

关键标定参数（详见 `dust_params.json`）：

- **κ = 2.8045×10⁻⁴ (1/m per mg/m³)**，等效悬浮直径 8.29 μm。在 <20 μm 档标定——该档
  光学反演与尘浓度计读数仅差 1.2 倍，Mie 计算与经验值互证（Q_ext=2.17）。
- **相位幂律（全局）**：b = 2.705×10⁻⁸，p = 1.460，R² = 0.888，n = 67 个实验室工况；
  分粒径档参数更优（R² 0.83~0.996），用 `bin_label` 启用。
- **浓度口径 = 尘浓度计口径**，与论文 Fig.6 一致，可直接对标井下浓度（0~810 mg/m³）。

### 口径红线（违反任何一条，评估结论作废）

1. **浓度只用仪器口径**（0~810 mg/m³）。文献/我们早先的"单分散反演浓度"与它差
   1.2~847 倍（随粒径增大），JSON 里 `archive_c_rec_bin` 仅为存档，**禁止混用**。
2. **单次散射口径**。β·R 大时丢点饱和是预期物理行为，不是 bug；往返 τ 超过 ~6 后
   透射 <0.25%，该区域结论标注保守性。
3. **本包只注入衰减丢点 + 相位漂移**。暗目标丢点、假点（Poisson+首次回波）、σ 噪声
   标度由 fog_models 模块承担，**勿重复注入**。

## 5. 解析参考表（验收时对照）

丢点率 = 1 − e^(−2κcR)，κ = 2.8045e-4：

| 工况 | R=10 m | R=30 m | R=60 m |
|---|---|---|---|
| c=50 mg/m³ | τ=0.28, 存活 75.5% | τ=0.84, 43.1% | τ=1.68, 18.6% |
| c=200 | τ=1.12, 32.6% | τ=3.37, 3.4% | τ=6.73, 0.1% |
| c=800 | τ=4.49, 1.1% | τ=13.5, ≈0 | 全丢 |

相位偏差 q/(1+q)·R ≈ b·c^p·R（全局参数）：

| c (mg/m³) | 30 m 处偏差 | 60 m 处偏差 |
|---|---|---|
| 50 | 0.25 mm | 0.49 mm |
| 200 | 1.86 mm | 3.71 mm |
| 500 | 7.09 mm | 14.2 mm |
| 810 | 14.3 mm | 28.6 mm |

高浓度长距离"全黑"是物理正确的：8 μm 等效悬浮尘在 800 mg/m³ 下能见度不足 10 m。

## 6. 验证清单

1. `python3 test_dust_error.py` → 9 PASS / 0 FAIL（已含丢点频率 vs 解析存活率的统计核对）。
2. **c=0 透传**：发 0 浓度，`/scan_dust` 与 `/scan_ideal` 逐束一致（偏差 <1e-12 m）。
3. **注入核验**：c=200，统计 30 m 附近 bin 的丢点率 ≈ 96.6%（上表）。
4. **修正闭环**：`/scan_dust` × `correct_scan` → 与 `/scan_ideal` 残差 < 1e-9 m
   （确定性偏置可精确逆；接噪声模块后残差回到噪声地板 ~0.02 m）。
5. **复现性**：`seed` 固定时 bag 回放逐位一致。

## 7. 非均匀尘场（进阶）

区域化尘场（巷道分段，每段一个 c）时，**逐束做路径积分**：
τ = Σ_i 2·κ·c_i·ℓ_i（ℓ_i 为该束在区段 i 内的长度），把结果传给
`inject_scan(..., path_tau=...)`，节点内 β(c) 自动失效。尘场发布格式由 Gazebo 侧同学
定义（建议 std_msgs/Float32MultiArray：区段长度数组 + 浓度数组），节点收到后先算 τ。

## 8. 已知边界与引用注意

- 单次散射口径，多散射修正未含（实验室 τ 最高 2.78 已进多次散射区，κ 系保守下限）。
- 相位参数拟合自实验室 8.15 m 光程；外推到井下光程时偏差随 R 线性放大（§5 表），
  属模型设计而非误差。
- 无假点、无暗目标丢点逻辑（fog_models 承担）；无 σ 噪声（V4 标度律模块承担）。
- 文献数值引用一律走本包 `dust_params.json`，原文各表数值已封存，不得直接抄引。
