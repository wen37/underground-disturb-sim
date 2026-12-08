> 当前配置以config/heading_route.json为准。route_monitor仍消费1号棱镜估计并按固定姿态扣除杆臂，不消费/body/estimate。历史测试结果保留原适用条件；不据此宣称当前双棱镜布局重新验收通过。

# 直线路线偏差监测（2026-11-19）

本轮在已有测量链路后增加独立路线判断节点 `route_monitor.py`。它只订阅 `/total_station/estimate`，不读取Gazebo真值。新增 `/heading/route_status`，并通过 `/heading/markers` 在RViz展示设计线、±50毫米容差线及判断文字。此轮完成实际Gazebo后台功能验证，未重新执行路线标记的完整GUI视觉验收。

## 路线与判断含义

配置位于 `config/heading_route.json`：设计路线从world平面坐标(0,85)到(0,105)，长度20米，沿+Y；面向前进方向时-X为左、+X为右。测试中沿其中5米连续前进，并复用已有左右偏移、噪声、遮挡工况。

机载棱镜安装坐标相对机身参考点为(0,-2.8,2.3)米；机身姿态固定，yaw=0。节点先从测得的棱镜位置扣除已知安装偏移，换算机身参考点，再计算到设计直线的有符号横向距离。

- 横向偏差小于等于±0.05米：ON_ROUTE，表示横向在容差内。
- 偏差小于-0.05米：OFF_ROUTE_LEFT。
- 偏差大于+0.05米：OFF_ROUTE_RIGHT。
- 观测无效或1秒没有新估计：UNKNOWN，偏差为空，不能判断是否正常。
- along_track_m是从路线起点沿前进方向的投影距离；within_segment独立记录是否在起终点之间。它不与横向偏离混淆。

50毫米是本次功能测试阈值，不是工业要求。机身姿态变化时，上述固定杆臂换算不成立；单个棱镜不能测出完整机身姿态，也不能判断截割头是否偏离。此轮没有新增真实光学跟踪或自动纠偏控制。

## 运行

```bash
cd /home/ll/cave_eval_ws/src/coal_heading
./run_scene.sh
```

另开终端读取实时路线判断：

```bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=157
ros2 topic echo /heading/route_status
```

后台功能复测（新建结果目录，不能使用已存在目录）：

```bash
source /opt/ros/humble/setup.bash
cd /home/ll/cave_eval_ws/src/coal_heading
python3 scripts/route_check.py --output /mnt/c/Users/ll/Desktop/route_check_$(date +%Y%m%d_%H%M%S)
```

复测会运行Gazebo及原有独立定位节点，路线监测只读估计；真值仅供已有评价程序使用。输出原始角距、估计、真值、逐采样路线状态和配置。域160与端口11360用于后台测试。

## 历史测试与边界问题（2026-11-19，非当前布局新验收）

首次测试发现一个问题：28.0秒开始有噪声时，测得位置因纵向噪声略微落到起点之前，初版将其判成OUTSIDE_ROUTE_SEGMENT。现在已将纵向起终点范围和横向超限分别输出，避免把纵向波动当作横向挖偏。初次失败日志保留，复测结果单独保存。

结果目录为Windows桌面 `掘进路线监测_20261119/复测`，summary.json给出最终通过状态与样本数。测试复用预设工况，左右偏移属于位置切换，不是连续渐进挖偏实验。下一步应新增“正常前进→逐渐偏离→回到路线”的连续轨迹，再评价越限发现时刻和报警延迟；在合作方允许偏差确定之前，不宣称工业达标。
