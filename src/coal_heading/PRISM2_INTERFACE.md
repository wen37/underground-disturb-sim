# 双棱镜观测与真值接口

| 话题 | 消息类型 | 来源 | 消费者 |
| --- | --- | --- | --- |
| /prism/truth | geometry_msgs/msg/PointStamped | prism_truth：1号光学中心世界坐标 | 采集、验证、原有GUI |
| /prism2/truth | geometry_msgs/msg/PointStamped | prism_truth_2：2号光学中心世界坐标 | 采集、验证 |
| /total_station/prism2/raw_observation | std_msgs/msg/String（JSON） | total_station_sensor_2 | dust_observer_prism2、采集 |
| /total_station/prism2/observation | std_msgs/msg/String（JSON） | dust_observer_prism2 | body_position_solver、采集 |

两路真值直接读取各自Gazebo链接的WorldPose，10 Hz发布，frame_id为world。
两路角距及倾角观测按stamp_ns精确配对。机身解算器不订阅真值。
本次补齐接口，不开启或改动随机噪声实验；默认场景acceptance=false，角距noise=false。

正常场景启动后，在新终端先加载ROS及工作空间环境，并设置export ROS_DOMAIN_ID=157，然后检查：

```bash
ros2 topic echo /prism2/truth --once
ros2 topic echo /total_station/prism2/observation --full-length --once
ros2 node info /body_position_solver
```

完整采集验证需先加载工作空间环境。以下采集器自行启动隔离场景并采集60秒，不用于附加到正在运行的场景：

```bash
source /opt/ros/humble/setup.bash
source install/setup.bash
export ROS_DOMAIN_ID=182
ros2 run coal_face_sim capture_prism_interfaces.py --output-dir ./experiments/prism_interfaces
ros2 run coal_face_sim check_prism_interfaces.py ./experiments/prism_interfaces/prism_interfaces_实际运行编号
```

结果包含raw_messages.jsonl、manifest.json、snapshot以及interface_report.json。
检查器用于无噪声基线，验证600个时刻、9路数据、两棱镜几何闭合和机身位置误差。
后续噪声实验应使用统计评价，不能沿用此检查器的1e-8 m基线阈值。
