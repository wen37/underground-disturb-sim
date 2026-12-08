> 当前使用入口（2026-11-26静态核对）。[工作空间总览](../../README.md)与[能力/实验索引](../../docs/CURRENT_STATUS.md)说明当前功能和历史实验边界。以下带日期的验收段落保留历史条件。

# 掘进定位场景

源码目录 coal_heading，ROS 包名 coal_face_sim。当前默认入口 heading.launch.py。
采用 v1 的10个连续直巷块，总长200米；新场景清理了综采设备与支巷。
设备为EBZ200H参考尺度的分部件盒体，非厂家CAD；只用于几何与定位验证。
安装坐标和误差假设见 config/heading_reference.json。

从工作区根目录启动：bash src/coal_heading/run_scene.sh rviz:=false
重新生成场景：按[双棱镜重建流程](DUAL_PRISM_SCENE.md)执行三个生成步骤；不要仅运行build_heading.py。生成器会写入场景和配置，仅需重编译时不要执行生成步骤。
构建：source /opt/ros/humble/setup.bash 后执行
colcon build --base-paths src/coal_heading --packages-select coal_face_sim --cmake-args -DBUILD_TESTING=OFF
执行实验：python3 src/coal_heading/scripts/run_heading_experiment.py --output <不存在的输出目录>
修改生成器后须重新生成并构建，安装目录不会自动同步源码。

机身参考点为模型地面基准；X横向、Y前进、Z向上。
当前测站、机身和双棱镜坐标以config/heading_reference.json及[双棱镜布置](DUAL_PRISM_SCENE.md)为准；机身初始Y=85 m。
默认5秒后以0.1m/s前进5米停止。实验入口会使用分阶段摆位/轨迹。
实验阶段之间直接重新摆位，不代表连续行驶或实际挖掘。
P3D输出 /ground_truth 50Hz；几何射线日志10Hz；旧距离实验采用离线解算；当前实时接口见下方一致性验收说明。

验收范围：网格采样净空、Gazebo射线遮挡、P3D真值、静态合成角距和动态偏距。
当前已实现双棱镜与倾角联合机身位置及姿态解算，见[BODY_POSITION.md](BODY_POSITION.md)。未实现真实厂商跟踪环路、完整粉尘光学波形、移站标定、岩石切削和履带动力学。
静态模拟采用2角秒和1mm+1.5ppm；动态沿用误差量级仅作理想研究基准。
棱镜常数视作正确补偿，不重复叠加；安装误差按每次安装固定偏置单列敏感性。


## 2026-11-18 一致性验收（历史单棱镜布局）

以下保留原实验条件，不作为当前双棱镜默认场景的验收说明。当前几何校验见[双棱镜说明](DUAL_PRISM_SCENE.md)，接口检查见[接口说明](PRISM2_INTERFACE.md)。
当前默认启动入口已包含实时角距解算节点。
- /prism/truth：geometry_msgs/PointStamped，独立Gazebo插件读取prism_optical_center链接世界位置，10Hz。
- /total_station/observation：std_msgs/String中的JSON，米/弧度角距、整数stamp_ns、valid/reason；不含真值坐标。
- /total_station/estimate：std_msgs/String中的JSON，world坐标、同一stamp_ns；无效时position=null。
- /ground_truth仍为机身base_link的P3D输出，不能直接与棱镜测量比较。
传感器与真值在物理步结束采样；解算器仅订阅角距，已通过ROS订阅图核验。
测站局部坐标系相对world的偏航角为0.35rad，用于验证非零坐标变换。
默认演示无噪声；10Hz是软件一致性验证频率，不是厂家TS16采样性能声明。

执行验收：加载ROS和本工作区install/setup.bash环境后运行
python3 src/coal_heading/scripts/acceptance_check.py --output <新的输出目录>
验收从仿真1.0秒至99.9秒逐帧严格配对，排除启动阶段，不插值、不采用最近时间匹配。
阶段：0-8秒静态点；8-28秒直线运动无噪声；28-88秒运动加噪声；88秒后遮挡恢复。
91-96秒挡板进入视线；无效结果必须为null，不得复用历史位置。
噪声模型为2角秒、1mm+1.5ppm；不包括安装/设站误差。
无噪声最大三维误差要求小于1微米；统计噪声RMSE与一阶理论值比值要求0.7-1.3。
几何验收范围限固定姿态、X=-0.1..0.1m、Y=30..50m的保守扫掠包络。
不把设备内部刚性装配交叠视为意外穿插；不验证任意转向、切削和履带动力学。


## 模型与GUI验收（2026-11-18）

已增加Gazebo设备外观、RViz测量显示和严格时间配对误差面板。默认启动包含GUI。完整启动方式、六组工况、实际结果和限制见 [GUI_ACCEPTANCE.md](GUI_ACCEPTANCE.md)。


## 路线偏差监测

已接入仅订阅全站仪估计的直线路线监测。测试阈值±50毫米，遮挡时输出UNKNOWN。适用条件、配置和复现方式见 [ROUTE_MONITOR.md](ROUTE_MONITOR.md)。


## 粉尘v2接入（2026-11-19）

当前全站仪已通过raw_observation→dust_observer→observation接入粉尘适配，默认关闭。安装路径、配置开关、验收和物理假设见 [DUST_V2.md](DUST_V2.md)。


## 参考距离静态粉尘实验
使用scripts/reference_static.py的prepare与audit入口。先prepare生成静态世界及A/B/C配置，再用dust_run.py的--world、--config、--no-noise、--case-title运行。具体命令与验收结果见lidar_dist_test/v2下本轮README.md。上游算法文件不变；适配器1.1增加显式use_upstream_default_phi以保留默认占位PSD标志。
