# Gazebo 粉尘测距误差交接包

## 仿真输入

- `mass_concentration_mg_m3`：场景总质量浓度，单位 mg/m³。
- `true_distance_m`：无尘真值距离，单位 m。
- 可选粒径谱比例：当前交接包固定使用 CSV 中的 Rosin–Rammler 质量谱。

基频 150 MHz、棱镜反射率 1 是实验设定。当前距离误差的经验拟合是由 8.149 m 实验距离得到。载波波长变化用于原实验机理分析，但已选的最佳误差模型为按粒径档拟合的质量阈值/幂律模型，输入中不要求再传波长。

## 误差符号和应用

算法输出 `distance_bias_m`，定义为 `measured_distance - true_distance`。拟合得到的修正量为正值，表示应加回到测距结果上的量，因此粉尘导致的预测偏差为负值。Gazebo 将 `measured_distance = true_distance + distance_bias_m`。

拟合标定距离为 8.149 m。为了接受任意真值距离，包内示例采用距离线性缩放 `bias(D)=bias(8.149)*D/8.149`。这是工程外推假设，不是本实验独立测得的距离律。验证模型适用性时建议把距离固定在 8.149 m。

## 计算步骤

1. 将总浓度 `C` 按质量分数 `w_i` 分配，得到档浓度 `C_i=C*w_i`。质量谱按 Rosin–Rammler 分布，`d*=38.4 μm, n=1.6`。
2. 对每档使用 `bin_concentration_calibration.csv` 中该档的图读浓度—投尘质量关系，按分段线性插值反求 `M_i`（g）。低于首个图读点时，采用过原点的首段比例延拓。高于任一档最高标定浓度时应报错，避免无提示外推。
3. 应用分档最佳拟合修正量 `delta_i`（mm）：`<20 μm` 为 `0.00144680071*M_i^2.25`；其他已拟合档为 `s_i*max(0,M_i-T_i)`。参数见 `selected_binwise_models.csv`。
4. 经验混合近似取 `delta_mix=sum(delta_i)`。粒径质量分数已用于拆分每档浓度，因此这里将各档预测偏差相加，不再二次乘质量分数。未拟合的 180–212 μm 档令其修正量为零，其质量分数约 `6.97e-6`，对总和影响可忽略。
5. 输出 `distance_bias_m=-(delta_mix/1000)*(D/8.149)`，然后 `measured_distance_m=D+distance_bias_m`。

## 示例误差输出

`concentration_scenario_errors.csv` 给出 8.149 m 下 0–1500 mg/m³ 的示例结果。`binwise_calculation.csv` 展开每个浓度下各粒径档的分配浓度、反演投尘质量和加权修正贡献。该浓度到投尘质量曲线来自论文图像数字化，属于近似读数。不能把 CSV 的小数位视为测量精度。

## 精度与边界

分档综合最优模型在加权留一验证下 MAE 0.232 mm、RMSE 0.291 mm；嵌套选型 MAE 0.295 mm、RMSE 0.402 mm。它们是原实验样本的内部验证指标，不是 Gazebo 或现场精度保证。模型训练中的输入质量单位是 g。图读浓度关系、各档测距拟合以及混合质量加权是三个经验环节。混合加权和距离缩放均为工程近似。

当前数据用于传感器测距偏差注入，不模拟粉尘颗粒的真实空间输运、非均匀浓度、粒子随机遮挡、棱镜污染或反射率变化。要做这些效应需要额外标定。

## 数据来源

- 粒径质量谱采用 Yan 等对长平矿 5304 工作面煤尘的现场粒径分布，并按 Rosin–Rammler 形式计算分档质量份额，参数 `d*=38.4 μm, n=1.6`，DOI `10.1021/acsomega.2c02739`。
- 分粒径的质量—浓度关系按用户提供的图中曲线数字化。图读点与投入质量匹配后存入 `bin_concentration_calibration.csv`，不是原始实验浓度表。
- 分档误差拟合参数来自本项目此前的加权模型选择结果。最佳结构为 `<20 μm` 幂律，其他已拟合粒径档采用质量阈值线性模型。
- 相关煤尘浓度图出自 Yan 等发表于 *Atmosphere* 2023, 14(5), 845 的研究，DOI `10.3390/atmos14050845`。

## Gazebo/C++ 接口伪代码

```cpp
double predict_bias_m(double concentration_mg_m3, double true_distance_m) {
  // 1) For each size bin, c_i = concentration_mg_m3 * mass_fraction[i].
  // 2) Invert that bin's tabulated concentration-vs-input-mass curve to M_i [g].
  // 3) Evaluate the selected per-bin correction delta_i [mm].
  // 4) delta_mix_mm = sum(delta_i), because the PSD already split concentration by bin.
  // 5) Return -(delta_mix_mm / 1000.0) * true_distance_m / 8.149.
}
```

See `gazebo_dust_model.hpp` for a dependency-free C++ implementation. Input and output are SI except the explicitly named concentration in mg/m³ and internal calibration mass in g.
