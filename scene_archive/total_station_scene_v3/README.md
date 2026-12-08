# 全站仪单棱镜二维定位场景 v3

本场景完成静态测量、五米直线行驶及路线偏距评价。使用通用角距噪声模型，不代表任何真实全站仪的矿井测量精度。掘进机采用原归档中的简化外廓；巷道复用必要的 SubT 网格。

## 运行环境

Ubuntu 22.04、ROS 2 Humble、Gazebo Classic 11、Python 3、NumPy、Matplotlib、CMake、Gazebo 开发依赖。现有环境已验证。源码在工作空间 `src/total_station_scene`；本目录也可从归档独立复制到其他位置构建。使用普通文件复制安装。

```bash
source /opt/ros/humble/setup.bash
cd ~/cave_eval_ws/src/total_station_scene
cmake -S . -B build_native
cmake --build build_native -j2
python3 verify_geometry.py
python3 experiment.py --output ../../experiments/my_analytic_run
python3 gazebo_capture.py --output ../../experiments/my_live_run
```

输出目录必须尚不存在，避免覆盖旧实验。加 `--gui` 可同时启动 Gazebo 客户端；已完成无界面验证，GUI显示效果未验收。每次启动均从同一起点运行：前5秒静止，以0.1米/秒沿Y方向行驶50秒，再静止到60秒后自动结束。

重新运行 `gazebo_capture.py` 并指定新输出目录就是已验证的复位方法。采用独立 ROS 域156、Gazebo端口11356；同一时间只运行一个本场景实例。脚本仅关闭自己启动的进程。

## 输入、坐标和接口

- `config.json`：观测模型、全站仪标定、棱镜安装偏置、采样率、噪声、路线定义。
- `world.sdf`：Gazebo实际布置与轨迹；改变安装几何时必须同时核对配置，当前不是自动双向同步。
- `motion.cpp`：运动学轨迹，未模拟履带接触、打滑、振动或掘进动力学。
- `measurement.py`：生成角距观测及独立定位解算。
- `live_station.py`：两个独立ROS节点。模拟传感器订阅真值并发布角距；定位节点仅订阅角距，不订阅真值。
- `/total_station/body_truth`：Gazebo P3D真值，100Hz。
- `/total_station/observation`：JSON角距观测，2Hz。
- `/total_station/estimate`：JSON机身二维坐标和横向偏距，2Hz。

世界X为横向、Y为前进、Z向上；水平角从测站局部X轴逆时针，竖角为相对水平面的仰角，长度米、角度弧度。正横向偏距为设计路线右侧。棱镜相对车体偏置为(0,-5.9,0.585)米。

单棱镜只直接定位点。车体参考点推算使用显式已知的固定航向0弧度；不能声称测得完整姿态。保留高度和斜距关系，最终评价二维坐标。站点偏置敏感性采用真实与估计外参分别配置。

## 复现统计与图表

```bash
python3 experiment.py --gazebo-truth ../../experiments/my_live_run/gazebo_truth.csv --output ../../experiments/my_replay_run
python3 report.py --analytic ../../experiments/my_analytic_run --gazebo ../../experiments/my_replay_run --output ../../experiments/my_report --qa-dir qa
python3 summarize.py --analytic ../../experiments/my_analytic_run --live ../../experiments/my_live_run --output ../../experiments/my_report
```

绘图使用Python。`qa`内保留绘图布局及碰撞审计脚本；碰撞审计依赖PyMuPDF，可在独立环境安装后逐张运行：

```bash
python3 qa/audit_figure_collisions.py ../../experiments/my_report/static_distance.pdf --json-out ../../experiments/my_report/static_distance.collision.json
```

每个解析/回放种子分别保存 `observations.csv`、`truth.csv`、`estimates.csv`、`evaluation.csv`、配置与汇总。无效观测保留空值及原因。统计单位为独立噪声种子，不能把同一轨迹上的多帧当成独立物理实验。回放的10个种子共享同一Gazebo轨迹。

## 已验证范围

2026-11-17：独立几何与20000次误差传播核验通过；300次解析实验；两次Gazebo进程启动，各6000帧真值；10次Gazebo轨迹噪声回放；实时120条定位输出。原始角距独立回读共40390条观测，误差汇总一致。

正负5厘米、10厘米的偏移方向均正确；显式20–23秒缺测产生6条无效观测。初始静止、行驶、末尾静止分别汇总。实时定位RMSE约2.28毫米，依赖人为设定的2毫米测距标准差和2角秒测角标准差。

## 限制及后续

1. 研究噪声参数不是厂家复现，更不是工程验收结论；设备、棱镜和合作方接口到位后更新。
2. 角距是由Gazebo坐标合成；未模拟真实光学跟踪、自动搜索、棱镜常数误差、大气改正及棱镜方向性。缺测仅为指定时间段，无几何遮挡/粉尘传播模型。
3. 非零延迟仅在回放中按采样与接收时刻分别评价；实时节点明确拒绝非零延迟配置。
4. 有意偏移、不同速度及距离扫描目前为解析实验；Gazebo实际验证为0.1米/秒、零横向偏移。GUI和在运行进程内调用重置服务尚未验证。
5. 未引入惯导融合、挖墙、点云、转弯或自动纠偏。
6. 原归档保留不变；当前源码用于后续修改，归档版本为本次可复现快照。新增商业模型前应核对授权与尺寸，当前无替换模型。

`asset_sources.json`保留复用模型来源记录；对外再分发前应核对上游模型授权。本地封装不宣称已获得全部第三方资源的再分发许可。
