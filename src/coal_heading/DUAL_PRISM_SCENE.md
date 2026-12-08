# 双棱镜场景布置

默认入口仍为 `bash src/coal_heading/run_scene.sh`。已运行的旧Gazebo不会自动重载，停止旧实例后重新启动。

世界坐标约定：+Y前进，Z向上。机身从(0,85,0.001)m出发，静止5秒后以0.1m/s前进5米，到Y=90停止。

| 点位 | 世界初始坐标/m | 机身局部偏移/m |
|---|---|---|
| TS16光学中心 | (-1.9,60,2.1) | 固定侧壁支架 |
| GPR1后视光学中心 | (0,10,3.0) | 顶板支护吊挂 |
| 后GRZ122 | (0,82.2,2.301) | (0,-2.8,2.3) |
| 前GRZ122 | (0,83.4,2.801) | (0,-1.6,2.8) |
| GUD90E中心 | (0,82.8,2.121) | (0,-2.2,2.12) |

两棱镜沿纵向间隔1.2米，前方2号棱镜比后方1号棱镜高0.5米，空间基线1.3米。三件设备分别由fixed关节直接绑定base_link，共用顶部刚性安装梁，不挂载截割臂或铲板。

机器使用工程黄、深灰履带及金属截齿；TS16采用绿白机架、深色光学件；GRZ122采用黑色端帽、浅蓝玻璃和红色环；GPR1采用黄色靶架和反射玻璃；倾角仪使用灰色金属外壳、浅色标牌及黑色RS485接口。均为几何近似外观，不是厂家CAD。GRZ122外廓采用92.5×165毫米；GUD90E外廓160×120×70毫米为未核实的建模假设。

## 自动校验

在工作区执行：

```bash
# 读取实际源场景，检查所有设备及前进5米的运动范围
python3 src/coal_heading/scripts/scene_validator.py --output ./scene_validation
```

或加载环境后校验安装后的默认场景：

```bash
# 运行已安装的校验器
source /opt/ros/humble/setup.bash
source install/setup.bash
ros2 run coal_face_sim scene_validator.py --output ./scene_validation_installed
```

输出scene_validator.json和中文场景校验报告.md。JSON包含各光学中心、局部安装偏移、各部件初始及扫掠包围盒、逐项墙体检查和303条光路记录。固定姿态下沿Y=85到90的扫掠包围盒检查是连续覆盖；通视按5厘米间距采样，另以Gazebo原生物理射线验证。

## 重建流程

确需恢复这套预设布局时依次执行，不能只运行旧生成器。这些脚本会写入world及配置，configure_dual_scene.py包含预设坐标，不是保留任意自定义配置的无损重建工具。仅修改普通节点或文档时无需重建场景。本次文档审计未执行这些写入步骤：

```bash
# 重建基础设备、外观和本次布局
python3 src/coal_heading/scripts/build_heading.py
python3 src/coal_heading/scripts/enhance_visuals.py
python3 src/coal_heading/scripts/configure_dual_scene.py
source /opt/ros/humble/setup.bash
colcon build --base-paths src/coal_heading --packages-select coal_face_sim --cmake-args -DBUILD_TESTING=OFF
```

configure_dual_scene.py可重复运行，不叠加安装零件。worlds/heading_200m.sdf为默认世界，heading_station/prism/backsight.sdf提供近景相机位置。

## 本次范围

本次完成设备布置、配色、固定关节、运行坐标同步及几何/通视校验。旧测量面板继续显示后棱镜定位，测站外参及安装偏移已经随场景更新。当前默认启动已经包含第二棱镜角距、模拟倾角观测及机身联合解算，分别见[倾角仪](INCLINOMETER.md)和[机身定位](BODY_POSITION.md)。模拟倾角不代表接入真实GUD90E硬件。

旧验收脚本中的Y=30至50米和单棱镜实验参数不适用于此次布局；使用本页指定scene_validator.py。本次修改前完整源码备份位于工作区scene_backups/dual_prism_20261120/coal_heading。


## 第二棱镜角距观测

- 第一棱镜保持 `/total_station/observation`，目标为 `prism_optical_center`。
- 第二棱镜公开观测为 `/total_station/prism2/observation`，目标为 `prism_front_optical_center`。
- 第二棱镜粉尘前原始观测为 `/total_station/prism2/raw_observation`；诊断为 `/dust/prism2/diagnostic`。
- 两路使用同一测站、同一10Hz仿真时间戳，各自执行物理射线遮挡判断；目前是理想同步模式，不模拟真实TS16轮测。
- 两路使用独立粉尘适配器实例及同一配置；公开观测不含内部理想距离。当前默认无噪声且粉尘关闭。

```bash
# 在已加载ROS环境且ROS_DOMAIN_ID=157的终端查看第二棱镜
ros2 topic echo /total_station/prism2/observation --full-length --once
```
