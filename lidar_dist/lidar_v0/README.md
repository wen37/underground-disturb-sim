> 当前场景默认使用lidar_v1；本目录仅在显式选择lidar_v0时加载。

# LiDAR消光研究模块

本目录为保留的旧版消光阈值模型，模块位于 `lidar_dist/lidar_v0/dust_model.py`，场景通过 `runtime/paths.py` 的 `DIST` 加载。`lidar_fixed_distance_test` 是受哈希保护的旧基线，不是当前研究调用入口。`audit/` 保存历史论文审核，里面的历史状态不代表当前实现。

本模块提供可运行、可解释的研究模型，尚未经过实际扫描仪或现场粉尘标定。数学与工程验收通过不等于真实设备效果得到验证。

## 三种模式

- `baseline` 或 `enabled=False` 原样返回合法有效距离。
- `mock` 返回原始距离加0.02m，仅作为历史链路对照，浓度不影响这个分支。
- `research` 计算相对消光和显式检测阈值。默认距离偏差与噪声均为零，没有采用论文争议相位修正，也没有实现粉尘假回波。

接口为 `measure(raw_range_m=..., concentration_mg_m3=..., enabled=..., rng=..., mode=..., config=...)`。使用 `load_config(path=None)` 得到配置对象，`model_parameters(config)` 导出实际参数；随机源每次实验初始化一次，不在每束重置。

距离单位m，浓度mg/m³。有效输入域为0<距离≤30m、0≤浓度≤20mg/m³；这是当前计算域，不是已经证明的物理有效域。非法输入或超出研究域报错，不静默外推。原始NaN/inf及其他无效扫描值由场景适配层识别保留，不传给单束模型。

## 模型与来源

默认 `tau = path_multiplier × extinction_per_mg_m3_m_inv × C_avg × raw_range_m`，`T=exp(-tau)`。分段线性消光下 `C_avg×L=Σ(C_i×L_i)`，背景长度也计入。路径倍数2是假设往返重合；T是相对无尘基线的信号比例，不是随机存活概率。

斜率0.00094846 m⁻¹/(mg/m³)借自 Li/Mao/Zhang 2023，DOI 10.3390/atmos14050845，第10页表3小于20μm组a1。在线性模型中相对无尘归一化消去截距。将此系数用于扫描仪、当前呼吸性粉尘分区及往返路径，属于未标定研究借用，不能称文献已验证此迁移。

阈值0.8为显式工程压力测试参数，用于覆盖有效与失效分支，既不是测得的接收门限，也不是论文的0.0620。T严格小于阈值时返回 `observed_range_m=None, valid=False`；等于阈值仍有效。其他输出包括state、transmission、optical_depth、bias_m、noise_m。

场景消息把模型None转成+inf；CSV/Excel保持空距离和失效状态，不能填零。原始有效性与模型输出有效性分别记录。有效回波偏差和噪声默认0，表示机制未标定而暂关闭，不表示硬件没有误差。非零噪声仅供离线合成测试；现场联调拒绝该配置以保持逐束独立验收。

## 运行

Ubuntu终端，已具备项目Python依赖时：

```bash
cd ~/cave_eval_ws/lidar_dist/lidar_v0
python3 check_model.py
python3 run_fixed_distance.py --output-root /mnt/c/Users/ll/Desktop/待验收/experiments
```

第二条命令运行fixed_case.json及二维参数扫描，写入新结果目录。可用 `--model-config` 指定另一份完整配置JSON。`prepare_input.py`会重写固定输入，复现已有证据时不应无故运行。

ROS场景须先加载现有环境，且已构建本项目原生插件：

```bash
source /opt/ros/humble/setup.bash
cd ~/cave_eval_ws/src/coal_heading_scene
LIDAR_DIST_VERSION=lidar_v0 python3 runtime/run_experiment.py --mode both --output-root /mnt/c/Users/ll/Desktop/待验收/scene_zones
LIDAR_DIST_VERSION=lidar_v0 python3 runtime/run_experiment.py --mode both --concentration 20 --output-root /mnt/c/Users/ll/Desktop/待验收/scene_fixed20
python3 runtime/audit_reports.py /mnt/c/Users/ll/Desktop/待验收/scene_zones/results/实际结果目录
python3 runtime/tests/test_adapter_invalid.py
python3 runtime/tests/test_path_model.py
```

四路主题为 `/heading/scan_raw`、`scan_baseline`、`scan_mock`、`scan_research`。诊断主题为 `/heading/research_diagnostics`，状态码R/V/T/O分别表示原始无效、研究有效、低于阈值、输出越界。独立观察器不导入生产模型，复算研究公式并检查每帧状态。运动真值速度来自P3D位姿有限差分，指令速度单列，不能用kinematic插件指令冒充实测速度。

## 已有验证与边界

本次交付根目录 `verification/model_20261113T204716` 保存14项模型测试及固定实验成功日志；`verification/adapter_path_20261113T204656_613400`保存原始无效输入、模型None适配和实际路径积分联合检查。`experiment_index.json`列出五组成功场景，含分区/固定20静态与运动、无尘静态。索引报告的时序抖动保留，不等于所有扫描间隔完全相同。

参数总表位于交付根目录 `research/parameter_sources.csv`。研究路线0.1m/s，运动2～22s、观察25.5s，是演示设定，不是实测掘进规律。当前几何仅支持校验器限定的无旋转场景，未实现逐束运动去畸变、粉尘反向散射假点、多次散射或真实设备接收功率模型。浓度为呼吸性粉尘代理输入，与论文筛分粉尘的转换仍未验证。

## 当前逐帧追溯策略

当前默认 `logging_mode=full_frames`，每个已处理帧的全部1081束均写入 `beam_detail.csv`，包含原始无效和研究无回波，不设时间间隔闸门。`csv_record_hz` 根据实际记录帧时间计算，不能把名义40Hz写成实测频率；这是持久化策略及运行统计，不是传感器性能证明。

独立审计要求 `saved_frames==frames`、`csv_rows==frames*1081`，帧ID连续、每帧束号唯一完整，并逐帧匹配运动记录时间。旧10Hz采样CSV保持不变，审计标为 `legacy_sampled_frames`，不能据此声称每帧输入输出均已保存。

本次全帧复跑目录为交付根 `final_reproduction_20261113T210503`，包含分区静态/运动、固定20静态/运动、无尘静态五组；查看各组summary与independent_audit判断运行和审计两个层次。旧experiment_index中早期结果不可冒充新的全帧复跑证据。
