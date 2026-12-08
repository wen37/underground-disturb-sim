# 粉尘测距偏差 v3

upstream逐字保留师弟交接包。dust_model.py适配现有双棱镜ROS接口；只加一次偏差，保留原始噪声，理想距离不进入公开观测。固定粒径谱，不接受v2的phi配置。无强度和失锁模型；超标定范围为DUST_OUT_OF_DOMAIN，不解释为物理失锁。

默认关闭粉尘。工作区构建后运行：

```bash
source /opt/ros/humble/setup.bash
colcon build --base-paths src --packages-select coal_face_sim
source install/setup.bash
bash src/coal_heading/run_scene.sh dust_config:="$(pwd)/lidar_dist/lidar_v3/fixed.json"
```

fixed.json为500 mg/m³联调配置，显式允许未经验证的设备迁移和距离线性缩放。标定距离8.149 m；混合相加和低浓度延拓均为经验假设。诊断保留对应标记。默认启动不传参数时关闭粉尘。

回退v2时同时传入dust_module_dir和对应dust_config，不可混用配置。原始C++头文件仅归档，不作为本次运行实现。
