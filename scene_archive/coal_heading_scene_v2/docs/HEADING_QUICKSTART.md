# 当前掘进场景运行步骤

在已具备ROS 2 Humble和Gazebo Classic依赖的Ubuntu终端执行。工作区是唯一活动开发入口，不从历史仓库副本重新部署。

```bash
source /opt/ros/humble/setup.bash
cd ~/cave_eval_ws/src/coal_heading_scene
# 仅在插件缺失或原生源码修改后构建，无须每次重建。
python3 runtime/build_native.py
python3 runtime/scene_validator.py --output-root /mnt/c/Users/ll/Desktop/待验收
python3 tests/test_contracts.py
python3 runtime/tests/test_adapter_invalid.py
python3 runtime/tests/test_path_model.py
python3 runtime/run_experiment.py --mode both --output-root /mnt/c/Users/ll/Desktop/待验收/scene_zones
```

`run_experiment.py`的`--output-root`必填；需要界面再加`--gui`。可用`--concentration 20`覆盖分区为固定20mg/m³，或用`--model-config`指定完整模型配置JSON。所有新结果写入指定输出根的`results`，调度/观察器日志写入`evidence/full_chain`。结果目录不覆盖历史；对实际输出运行`python3 runtime/audit_reports.py 实际结果目录`独立回读检查。

构建输出仍位于工作区`build/heading_native`、`install/heading_native`和`log/heading_native`。清理时不要删除运行所需插件。当前共享模块为工作区`lidar_dist/dust_model.py`，旧`lidar_fixed_distance_test`只作受保护基线，保留旧哈希检查。

四路扫描为raw、baseline、mock、research。baseline直通，Mock固定+0.02m，research按路径浓度计算相对消光并依据显式工程阈值产生有效回波或无回波。研究无回波在消息中为+inf，在CSV/Excel中为空距离；原始有效性和输出有效性分别记录。不能把Mock统计当研究精度，也不能把未标定研究参数当真实硬件参数。

当前路线为0.1m/s演示设定，IDLE 0～2s、TRAVEL 2～22s、CUTTING_SIMULATED 22～25s，移动2m；程序从路线推导总观察25.5s。静态3s期望120～121帧，运动25.5s期望1020～1021帧。四路按时间配对，平均频率满足40±1Hz（代码严格小于1Hz误差），零漏处理、零对齐拒绝、无≥50ms源长间隔；24～26ms外间隔如实记录为抖动。

预热要求连续2s就绪，位姿对齐误差≤25ms，中心几何误差<1cm。P3D原始位姿有限差分速度与指令分开；非启停边界速度误差<1mm/s，边界±50ms差分窗单列排除数量。以上是工程验收门槛，非厂家精度证明。

模型说明见工作区`lidar_dist/README.md`，坐标与历史工程决策见[HEADING_INTEGRATION.md](HEADING_INTEGRATION.md)。交付根的`experiment_index.json`记录本次真实场景结果，`research/parameter_sources.csv`记录参数来源。论文历史审计位于`lidar_dist/audit`，不得用历史状态描述当前实现。

## 当前逐帧追溯策略

当前默认 `logging_mode=full_frames`，每个已处理帧的全部1081束均写入 `beam_detail.csv`，包含原始无效和研究无回波，不设时间间隔闸门。`csv_record_hz` 根据实际记录帧时间计算，不能把名义40Hz写成实测频率；这是持久化策略及运行统计，不是传感器性能证明。

独立审计要求 `saved_frames==frames`、`csv_rows==frames*1081`，帧ID连续、每帧束号唯一完整，并逐帧匹配运动记录时间。旧10Hz采样CSV保持不变，审计标为 `legacy_sampled_frames`，不能据此声称每帧输入输出均已保存。

本次全帧复跑目录为交付根 `final_reproduction_20261113T210503`，包含分区静态/运动、固定20静态/运动、无尘静态五组；查看各组summary与independent_audit判断运行和审计两个层次。旧experiment_index中早期结果不可冒充新的全帧复跑证据。
