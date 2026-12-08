# 双棱镜与双轴倾角仪联合定位

依据桌面文档的同步观测方案，机身参考点采用base_link，初始世界坐标(0,85,0.001)m。
示意图约束为双棱镜纵向间距1.2m、前棱镜比后棱镜高0.5m。
文档没有给出完整的参考点到各棱镜三维偏移，因此沿用已建模安装标定：
P1=(0,-2.8,2.3)m，P2=(0,-1.6,2.8)m，相对base_link。
这些安装标定和测站外参由config/heading_reference.json读取。

heading.launch.py自动启动body_position_solver.py，输出/body/estimate（String JSON）。
该节点只订阅/total_station/observation、/total_station/prism2/observation、/inclinometer/observation。
不订阅/ground_truth、/prism/truth或Gazebo模型状态。
倾角仪传感器层用真值模拟测量，解算层只消费观测，这是两层独立职责。

将两个角距转换为世界坐标P1、P2，倾角约定R=Rz(yaw)Rx(pitch)Ry(roll)。
先将安装基线r2-r1用RxRy倾斜，比较其水平投影与观测基线的方位求yaw。
机身参考点位置 t = ((P1-Rr1)+(P2-Rr2))/2。
因此不会将两个棱镜的0.5m安装高差误当成机身俯仰角。
输出position=[X,Y,Z]单位米，yaw/pitch/roll单位弧度；yaw=0时机身朝+Y。
reference_disagreement_m为两个独立杆臂换算结果的距离，属于一致性诊断，不是真值误差。

三路必须拥有相同stamp_ns，按时间缓存，不使用最新值混配。
倾角仪默认10Hz采样相位已与仿真时间网格对齐；启动首条未配齐消息可能报告无效。
缺一路超过1秒墙钟时间则输出valid=false、position=null；遮挡及倾角无效也输出无效。
本默认节点未实现2.4秒轮测补偿；独立异步与补偿实验保存在experiments/async_experiment3及experiments/compensation_experiment4，不默认启动。
当前正交安装、准静态倾角模型不包含安装旋转误差、振动加速度及通信延迟。
默认场景观测无噪声。开启倾角仪误差后会自然传递到机身位置估计。

查看：ros2 topic echo /body/estimate --full-length --once
原有/total_station/estimate及GUI仍为1号棱镜位置，不是机身位置。
