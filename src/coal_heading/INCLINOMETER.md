# 双轴倾角仪

启动 heading.launch.py 自动发布 `/inclinometer/observation`（std_msgs/String JSON）。
传感器层读取 `/ground_truth`，当前 gud90e_link 与 base_link 固定且旋转相同。
安装位置不影响静态倾角；修改安装旋转后必须同步修改传感器转换。

坐标：+Y 前进、+Z 向上。pitch 绕 +X，正值为机头抬起；roll 绕 +Y，正值为 +X 一侧下降。
使用 R = Rz(航向) Rx(pitch) Ry(roll) 的倾角约定，不可直接当作常规 XYZ 欧拉角。
由世界竖直在机身系的分量 u 求 pitch=atan2(uy,hypot(ux,uz))，roll=atan2(-ux,uz)。
只处理正常直立范围 uz>0，超限输出 valid=false，角度为 null。

输出角度单位 rad，时间为输入真值的仿真时间。默认10Hz，受真值发布频率限制。
noise_enabled=false 时无偏差无噪声；true 时每轴加入 bias_deg + N(0,sigma_deg²)。
两轴独立抽样，固定种子可复现；仿真时间回退会重置随机序列。
方差字段只描述随机噪声，不包含固定偏差。
config/inclinometer.yaml 的0.02度标准差仅为示例，不是GUD90E精度。
可通过 inclinometer_config:=配置绝对路径 指定其他配置，无需重编译。

当前为准静态角度传感器模型，不模拟加速度/振动、滤波、温漂或通信延迟。
不输出航向和完整姿态四元数，不修改机身真值，也不改变既有全站仪定位解算。
默认水平直线运动的 pitch/roll 为0，这是预期结果。
