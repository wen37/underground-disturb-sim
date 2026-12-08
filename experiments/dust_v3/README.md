# v3粉尘扰动实验操作说明

源码在工作区experiments/dust_v3/scripts；本目录保存原始运行、独立配置、统计表、图像和报告。未完成阶段不能作为最终结果。原v3模型、标定数据和fixed.json均不覆盖；根upstream的SubT资源不修改。

## 环境与构建

Ubuntu22、ROS2 Humble、Gazebo Classic；CPU运行，无需GPU。系统分析依赖可用`sudo apt install python3-numpy python3-pandas python3-matplotlib python3-pip`安装。ROS与Gazebo沿用已配置环境。本次PDF审计依赖隔离安装于experiments/dust_v3/tools/python。

```bash
cd ~/cave_eval_ws
source /opt/ros/humble/setup.bash
colcon build --base-paths src --packages-select coal_face_sim
source install/setup.bash
export DUST_RESULTS=/mnt/c/Users/ll/Desktop/粉尘v3实验结果_20261127
```

## 从头复现A验收

新结果目录先运行短时真实场景，再进行同输入ROS回放；probe阶段不要求已有A门槛。

```bash
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage probe
python3 experiments/dust_v3/scripts/validate_integration.py --output "$DUST_RESULTS"
```

重复A验收时增加`--retry`，原验收目录先归档保留。只有A通过才允许pilot/single/formal。建议从新的输出目录复现，原正式结果保留不覆盖。

## 单次、调试及批量

```bash
# 单工况；默认120秒计分，噪声包括测距、测角和倾角。
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage single --concentration 500 --seed 0 --noise
# 快速10秒调试，不替代正式完整轨迹。
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage single --concentration 500 --duration 10
# 五组试运行及验收。
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage pilot
python3 experiments/dust_v3/scripts/evaluate_results.py --output "$DUST_RESULTS" --stage pilot
# 正式77组B和11组D；先检查A与pilot门槛。
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage formal
# 同一命令自动跳过captured工况，失败尝试保留后重试。
# 显式重跑一个已采集但需要重验的工况，旧尝试保留为_failed_时间戳目录。
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage formal --retry-run B_n1_c500_s0
```

不要在已占用的实验域中同时启动第二批；后续运行器提供文件互斥锁。正式统计仅纳入标准工况目录，不纳入_failed_归档、single调试和pilot记录。

## 评价、距离敏感性与绘图

```bash
python3 experiments/dust_v3/scripts/evaluate_results.py --output "$DUST_RESULTS" --stage formal
python3 experiments/dust_v3/scripts/distance_sensitivity.py --output "$DUST_RESULTS"
python3 experiments/dust_v3/scripts/plot_results.py --output "$DUST_RESULTS" --stage formal
```

数据匹配采用整数纳秒与target_id；机身真值要求world/base_link且同刻，最大允许时间差0 ns。120秒窗口为仿真[2,122)秒，10 Hz共1200个预期采样，每帧有效性和缺失状态保留。各有效比例分母为预期1200，不以删除缺测后的行数作分母。5秒开始运动，55秒停止，窗口覆盖整条默认5米轨迹。

动态浓度使用相对时间stamp_ns/1e9-2，配置文件已将六段边界平移到绝对仿真时间[2,122)。噪声使用相同种子、通道和采样时间控制；不同浓度必须通过原始消息哈希完全一致检查。

## 记录与清理

每组results/<run_id>包含raw.jsonl.gz、manifest.json、noise.json、dust.json、world.sdf、run.launch.py、launch.log、sha256.json；评价后增加paired_observations.csv、position_errors.csv。运行图位于manifest.graph。压缩JSONL为原始完整消息，CSV为派生评价表。

串行运行器只对自己创建的进程组发SIGINT，超时再SIGTERM，不使用全局pkill，不清理用户其他场景。手动中断请在对应启动终端Ctrl+C并等待退出；检查`pgrep -af gzserver`确认本实验子进程已退出。异常清理只针对日志中该次进程PID，不对其他进程操作。启动域169、Gazebo端口11369；A受控回放域170。

## 模型解释

500 mg/m³只是联调工况；全部结果属于经验模型仿真。标定距离8.149 m，任意距离线性缩放、粒径档偏差相加和低浓度延拓都是既定假设。v3不提供回波强度、物理失锁或三维粉尘输运。模型越界不是物理失锁。没有开展补偿、校正或纠偏。

## 分实验与控制测试

```bash
# 分别执行B和D，合并完成后再进行formal统一评价。
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage formal --only-experiment B
python3 experiments/dust_v3/scripts/run_experiment.py --output "$DUST_RESULTS" --stage formal --only-experiment D
# 可配置动态重复次数；本次正式交付使用10。更改时评价器须使用相同--dynamic-repeats。
python3 experiments/dust_v3/tests/test_controls.py --output "$DUST_RESULTS/reports/control_tests.json"
python3 experiments/dust_v3/scripts/verify_position_transfer.py --output "$DUST_RESULTS"
python3 experiments/dust_v3/scripts/generate_report.py --output "$DUST_RESULTS"
python3 experiments/dust_v3/scripts/completion_audit.py --output "$DUST_RESULTS"
```

桌面scripts和tests是归档副本；上述命令从工作区原目录执行，其路径按工程位置解析。墙钟调度率调整及配对证明见reports/simulation_throughput.md，物理步长和仿真采样率始终不变。
