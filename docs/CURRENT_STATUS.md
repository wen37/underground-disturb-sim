# 当前能力与实验索引

核查日期：2026-11-26。以下根据实际源码、配置与启动文件静态核对；没有重新启动仿真。

## 当前启动与安装

在工作空间根目录，已有构建可使用`bash src/coal_heading/run_scene.sh`。脚本加载ROS2 Humble和本工作空间install/setup.bash，设置ROS_DOMAIN_ID=157、Gazebo端口11357，调用coal_face_sim的heading.launch.py。请勿与同域同端口的已有实例并行启动。

无窗口启动可传`gui:=false rviz:=false`；gui同时控制Gazebo界面和测量面板。已有运行进程不会自动重载文件。

需要构建时：
```bash
source /opt/ros/humble/setup.bash
colcon build --base-paths src/coal_heading --packages-select coal_face_sim --cmake-args -DBUILD_TESTING=OFF
source install/setup.bash
```

CMake复制worlds、config、launch、模型及指定脚本；工作空间顶层lidar_dist/lidar_v2也复制到安装包的share/coal_face_sim/dust/lidar_v2。只复制src会遗漏粉尘依赖。源文档未被统一安装，安装目录已有文档不是自动更新的当前说明。

主launch声明dust_config、inclinometer_config、gui、rviz；实际--show-args还显示被包含的Gazebo入口提供server参数。默认world固定为安装目录worlds/heading_200m.sdf，没有公开world参数。场景重建见[双棱镜说明](../src/coal_heading/DUAL_PRISM_SCENE.md)，普通构建不要求重建场景。

## 默认能力与字段

默认启动两路粉尘适配、模拟倾角、机身联合定位、1号棱镜定位、路线监测及可选GUI/RViz。默认粉尘关闭、倾角噪声关闭；全站仪随机噪声还受acceptance标志及实验时间窗控制，不能仅凭noise_enabled字段认定已开启。

公开角距JSON含stamp_ns、frame_id、target_id、units、valid、noise、reason、hit、range_m、azimuth_rad、elevation_rad及dust诊断。距离米、角度弧度、时间整数纳秒；无效角距为null。内部raw含ideal_range_m，用于模拟和评价，公开适配层不转发此字段。

双棱镜及倾角按相同stamp_ns联合解算，不做最近邻混配。/body/estimate表示base_link，/total_station/estimate及原GUI表示1号棱镜。/ground_truth为机身真值，/prism/truth和/prism2/truth为各棱镜真值；评价时必须比较同一对象。route_monitor仍为固定姿态下由1号棱镜扣杆臂的路线判断，不能等同于联合位姿控制。

10Hz为仿真观测设置，不是TS16性能认证。设备位置和安装外参是仿真设计；倾角0.02度为示例标准差，不是厂家精度。具体坐标集中维护在config/heading_reference.json及双棱镜说明。

## 误差评价与新题目

reference_static.py计算测距误差=(观测距离−参考距离)×1000，单位mm；位置误差=(估计坐标−同对象真值)×1000。三维RMSE=sqrt(mean(ex²+ey²+ez²))，距离RMSE=sqrt(mean(ed²))。无效样本不填零；误差统计应与有效率同时报告。GUI累计统计与某个实验时间窗统计不等同。

当前全站仪传感器输出和公开适配白名单中未提供回波强度；未在默认链路发现以回波强度预测偏差或自适应校正的实现。已有dust_model按浓度、粒径份额及理想距离生成偏差，再将bias_m加到原始距离，属于仿真注入。旧LiDAR资源存在强度字段也不能证明全站仪具备该功能。

毕设《基于回波强度的自适应激光测距校正方法研究与实现》将复用误差评价底座；回波强度获取、配对标定数据和自适应校正属于待实现/待验证能力。主要参照为用户指定的博士论文《煤矿智能化综采工作面设备精确定位关键技术与应用研究》，文件可访问性见本次审计记录。不将旧论文结果或新参考论文结论自动视为本平台实测结论。

## 实验与验收范围

| 路径（工作空间相对） | 用途与范围 |
|---|---|
| experiments/prism_interfaces | 双棱镜同步接口采集及验证记录 |
| experiments/gaussian_experiment2 | 独立随机噪声实验，不默认启动 |
| experiments/async_experiment3 | 独立异步实验，不默认启动 |
| experiments/compensation_experiment4 | 独立补偿实验，不代表在线默认解算已补偿 |
| experiments/route_correction5 | 纠偏实验材料，默认入口未启动纠偏控制器 |
| experiments/total_station_v3_* | 历史全站仪研究与报告，按各自快照解释 |
| lidar_dist_test/v2 | 历史粉尘实验，见RESULTS_INDEX.md |
| lidar_fixed_distance_test | 历史固定距离Mock实验，非当前全站仪默认模型 |
| scene_archive、scene_backups | 历史场景与代码备份，不是当前入口 |

当前几何轻量校验入口为`python3 src/coal_heading/scripts/scene_validator.py --output 新目录`，仅覆盖该脚本定义的几何条件。双棱镜采集/检查见[接口说明](../src/coal_heading/PRISM2_INTERFACE.md)，采集会启动隔离仿真，非只读检查；本次未执行。旧acceptance_check.py、visual_demo.py、route_check.py和粉尘验收用于专用历史轨迹，不能拿旧通过记录认定当前布局通过。

## 故障定位

话题不可见时先核对ROS环境、工作空间overlay及ROS_DOMAIN_ID；配置未生效时核对install复制文件与实际launch参数；不配对或无效时检查stamp_ns、target_id、valid/reason和缺路超时。不要以重用上一条位置或填零掩盖缺测。需要参数或world更改时应先停止自己启动的旧实例，本次审计不关闭任何已有进程。
