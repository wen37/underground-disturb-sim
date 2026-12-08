# 掘进场景当前入口

S01_subt_heading 包含 SubT 巷道、固定 LiDAR、掘进机简化外廓和机身靶标，支持静态与运动实验。

本地工作区是唯一开发入口。运行步骤见 [操作说明](docs/HEADING_QUICKSTART.md)，当前共享扰动模块位于工作区根目录 `lidar_dist`，同时提供 baseline、固定偏差 Mock 和 research 三个分支；`lidar_fixed_distance_test` 仅保留受保护历史基线。GitHub 仅作为本地项目的备份，不用于向本地部署另一套文件。

references 保留第三方来源记录；当前运行资源位于 support 中。

当前命令必须指定 `--output-root`。静态观察3秒，正式运动观察25.5秒（路线末端25秒加0.5秒）；独立观察器核对raw/baseline/mock/research四路扫描和研究诊断。研究模型尚未经过设备或现场标定。

## 当前逐帧追溯策略

当前默认 `logging_mode=full_frames`，每个已处理帧的全部1081束均写入 `beam_detail.csv`，包含原始无效和研究无回波，不设时间间隔闸门。`csv_record_hz` 根据实际记录帧时间计算，不能把名义40Hz写成实测频率；这是持久化策略及运行统计，不是传感器性能证明。

独立审计要求 `saved_frames==frames`、`csv_rows==frames*1081`，帧ID连续、每帧束号唯一完整，并逐帧匹配运动记录时间。旧10Hz采样CSV保持不变，审计标为 `legacy_sampled_frames`，不能据此声称每帧输入输出均已保存。

本次全帧复跑目录为交付根 `final_reproduction_20261113T210503`，包含分区静态/运动、固定20静态/运动、无尘静态五组；查看各组summary与independent_audit判断运行和审计两个层次。旧experiment_index中早期结果不可冒充新的全帧复跑证据。
