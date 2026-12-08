> 历史实验记录：保留当时坐标、命令、结果和外部路径，不作为当前默认场景的复现承诺。复现实验须使用对应结果目录内快照/配置，并核实外部文件仍存在。当前入口见[README](README.md)，当前实验索引见[CURRENT_STATUS](../../docs/CURRENT_STATUS.md)。

# 模型与GUI可视化验收（2026-11-18）

本轮直接修改 `src/coal_heading`，ROS包名仍为 `coal_face_sim`。未修改 `scene_archive`。本报告的结论针对固定姿态、已知测站外参的棱镜三维位置验证，不是实际TS16精度认证。

## 实际完成

- Gazebo：履带滚轮与履带板、机身分区与散热格栅、铲板、截割臂及液压杆示意、带齿截割头、后部棱镜和支架；全站仪底座、双侧支撑、望远镜及光学中心标记；连续200米巷道地面中心线及10米刻度。
- RViz：真实坐标下的设备、光学中心、中心线、前进箭头、距离数字、观测连线、真值/估计轨迹、工况/有效状态、历史位置提示与图例。三个观察视角可重复调用。
- Qt面板：整数纳秒时间戳严格配对，坐标以米显示，误差曲线以毫米显示；偏置、三维RMSE、三维最大误差及有效样本数；真实路线偏距和测量误差分别显示。
- 观测遮挡时删除当前估计标记，历史点停留在最后有效位置；连线的红/绿状态来自实际观测。缺测时面板提示等待，RViz连线灰色、删除当前估计并显示历史标记。每轮启动及时间回退清空缓存、轨迹与统计。
- 默认启动GUI；`gui:=false`时不启动Qt窗口。原话题含义保持不变；新增 `/heading/markers` 和用于显示的静态 `world→station` TF。

## 启动与复现

在Ubuntu22终端执行，首次或源码修改后构建：

```bash
cd /home/ll/cave_eval_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select coal_face_sim
source install/setup.bash
```

日常场景：

```bash
cd /home/ll/cave_eval_ws/src/coal_heading
./run_scene.sh
```

完整可视化验收（104秒仿真时间，自动收尾，只关闭本脚本启动的进程）：

```bash
cd /home/ll/cave_eval_ws/src/coal_heading
source /opt/ros/humble/setup.bash
python3 scripts/visual_demo.py \
  --output /mnt/c/Users/ll/Desktop/GUI_replay_$(date +%Y%m%d_%H%M%S) \
  --view overview --duration 104 --record
```

输出目录必须不存在，避免覆盖旧数据。只运行一个 `visual_demo.py` 实例：其ROS domain为161，Gazebo端口11361。`--view station`和`--view prism`分别使用测站观察和棱镜近景；RViz的Views列表还提供Station和Prism close-up，可双击切换。近景是固定观察位置，机器前进后应重新选择合适视角，并非自动跟随相机。

后台几何与测量回归（独立domain160、端口11360）：

```bash
python3 scripts/acceptance_check.py \
  --output /mnt/c/Users/ll/Desktop/GUI_regression_$(date +%Y%m%d_%H%M%S)
```

需要重新生成场景时依次运行 `python3 scripts/build_heading.py`、`python3 scripts/enhance_visuals.py`，然后重新构建。不能仅运行builder，否则会回到基础外观；enhancer应紧接builder执行，不能在已增强世界上重复叠加。

## 六组工况与结果

所有工况使用同一个验收入口，运行时SDF保存为各结果目录的 `demo.sdf`。随机种子20261118。位置单位米，误差统计单位毫米。坐标约定：+Y前进，+Z向上；面向+Y时-X是左侧、+X是右侧，不能用相机画面左右替代世界坐标方向。

| 工况 | 仿真时间与配置 | 验收结果 |
|---|---|---|
| A 静态无噪声 | 0–2秒：机身Y=30；6–8秒：机身Y=50 | 通过。GUI记录39个静态样本；最大三维误差1.17684×10⁻¹¹ mm，属于浮点数值零。 |
| B 运动无噪声 | 8–28秒，机身Y=30→35，X=0 | 通过。8.0–27.9秒共200个样本，实际采样位移5.000 m；最大误差9.58914×10⁻¹² mm。 |
| C 左右偏移 | 2–4秒：X=-0.1；4–6秒：X=+0.1 | 通过。各20个样本；面板真值与估计分别显示-0.100000/+0.100000 m，测量误差仍接近零。 |
| D 有噪声 | 28–88秒，沿+Y以0.1m/s移动；采用已有2角秒与1mm+1.5ppm模型 | 通过。600个样本；三维RMSE=1.066402927 mm；最大误差3.681329005 mm；XYZ偏置=(0.011808309,0.067084838,-0.002559860) mm。 |
| E 遮挡与恢复 | 88秒后机身Y=40；实体挡板91–96秒进入视线 | 通过。射线命中 `occlusion_panel::base_link::panel_collision`；91.0–95.9秒50个样本无效，估计与误差均为空；96.0秒恢复。实际RViz窗口观察到连线由绿变红。面板录像包含恢复。 |
| F 重启复现 | 相同配置、相同种子再次完整运行 | 通过。run1/run2共同1041个采样时刻的真值、估计、误差和状态逐项完全相同；两轮第一样本N=1。另执行一次同进程时钟回退，清空历史后0.1秒第一样本N=1。 |

GUI逐记录核对：原始truth/observation/estimate与显示坐标、误差、状态一致，累计统计重新计算差异为0。最终展示修正后重新完整运行，与首轮共有1040个相同采样时刻，显示记录（含统计）差异为0。末端因退出检查与刷新批次，run1记录到104.1秒，final_gui约104.0秒；不按行号比较，只比较共同时间戳。

噪声模型参数沿用工程现值，不把厂家精度表达式严格等同于统计分布；此处只是既有模拟模型下的结果。面板标题“All valid samples since reset”表示本轮所有有效样本累计，不等同于D阶段600个样本统计。无效样本不进入误差统计。三维RMSE定义为sqrt(mean(ex²+ey²+ez²))。

## 模型与链路回归

- 12个直接定义的碰撞体、所在模型/链接坐标与此前验收SDF语义一致；外观修改未改变碰撞体。巷道仍引用相同SubT资源。
- 新增外观及旧碰撞包络共206项净空检查通过；固定姿态、机身X∈[-0.1,0.1]且Y∈[30,50]的连续扫掠包络不与巷道碰撞三角网格相交，跨设备包络无重叠。
- 同一设备的刚性装配接合不按干涉故障计；支架接地允许0.6mm接触容差，不能把这个结论外推到任意姿态或整段200米。
- 990个预定回归采样时刻全部严格对齐；无噪声误差、噪声范围、遮挡有效性等9项检查通过。
- ROS订阅图检查：station_solver只订阅观测，不订阅 `/prism/truth` 或 `/ground_truth`。估计与真值的比较对象均为棱镜光学中心，非机身base_link。

## 成果文件

Windows桌面目录：`掘进模型GUI验收_20261118`。

- `final_gui/live_panel.mp4`：最终101.2秒实际Qt窗口采样录像，含静态、左右偏移、前进、噪声、遮挡及恢复。不是离线绘制曲线，也不是Gazebo/RViz三窗口拼接录像。采用实际窗口10fps采样编码，可能因刷新丢帧产生轻微时间压缩，仿真时间以画面Sample为准；没有后期修改坐标、误差或状态。
- `heading_gazebo_overview.png`、`heading_gazebo_station.png`、`heading_gazebo_prism.png`：实际Gazebo窗口截图。
- `heading_rviz_overview.png`、`heading_rviz_station.png`、`heading_rviz_state.png`：实际RViz窗口截图，state为红色遮挡连线。
- `final_gui/panel_01.png`至`panel_08.png`：实际面板各阶段截图。
- `run1/`、`run2/`、`final_gui/`：逐消息原始日志 `gui_stream.jsonl`、完整运行SDF、运行日志；种子见SDF传感器配置。
- `reset_gui/`：实际时钟回退运行；`pause_gui/`：暂停数据流/恢复的补充检查。
- `display_samples.csv`、`visual_audit.json`：逐样本误差及首两轮核对。
- `final_evidence.json`：碰撞语义对比、时钟回退和最终显示复测、源码哈希。
- `visual_geometry.json`：206项外观/碰撞包络净空明细。
- `regression/`：独立测量链路回归原始truth、observation、estimate、errors.csv和summary.json。

## 限制与未验证范围

- 外观是参考尺度的可辨认简化模型，不是厂家精确CAD。望远镜没有伺服跟踪动画，静态外观不能当作真实跟踪控制。
- 真值与角距都基于Gazebo场景状态；角距由独立传感器插件合成，解算节点不读真值。验证的是仿真链路及显示一致性，不是实际光学成像、ATR锁定、粉尘和反射特性。
- 测站(-1.9,5,2.1)、已知外参yaw=0.35rad；棱镜相对机身(0,-5.25,2.15)。只验证固定姿态的棱镜三维位置，没有完成机身六自由度或截割头定位。
- 10Hz为研究验证采样率，不代表TS16实际跟踪频率。验收各阶段之间直接切换预设模型位置，存在工况切换跳变；它们不是连续物理掘进轨迹。B段内是完整连续5米运动。
- RViz总览的小文字需要切换近景查看，精确数值以大字体面板为主。标记球尺寸为可见性放大，位置没有放大；图中误差没有暗中扩大为物理偏移。
- 本轮已实际启动Gazebo、RViz和Qt并观察多个动态状态；六组结论不是仅凭无界面运行或单张截图。没有验证任意姿态、全200米运动、真实设备性能、移站和纠偏策略。
