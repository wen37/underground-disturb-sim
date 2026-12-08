> 历史实验记录：保留当时坐标、命令、结果和外部路径，不作为当前默认场景的复现承诺。复现实验须使用对应结果目录内快照/配置，并核实外部文件仍存在。当前入口见[README](README.md)，当前实验索引见[CURRENT_STATUS](../../docs/CURRENT_STATUS.md)。

# 参考距离下静态粉尘测距与定位一致性实验

日期：2026-11-19。结果目录：lidar_dist_test/v2/26_1119_1603。

## 核心结果

本轮已实际运行Gazebo、独立定位节点和GUI。固定光学中心斜距8.149米、均匀浓度300 mg/m³、关闭测角和测距随机噪声后，原包细尘示例产生的-1.325273825毫米偏差正确进入测距与三维定位；默认均匀PSD触发失锁，测量和当前定位均为空。

| 组别 | 完整配对 | 有效 | 缺失 | 无尘测量距离 m | 最终测量距离 m | 原包粉尘偏差 mm | 验收 |
|---|---:|---:|---:|---:|---:|---:|---|
| A 关闭粉尘 | 100 | 100 | 0 | 8.149000000000 | 8.149000000000 | 0 | 通过 |
| B phi_fine | 100 | 100 | 0 | 8.149000000000 | 8.147674726175 | -1.325273825 | 通过 |
| C 默认均匀PSD | 100 | 0 | 0 | 8.149000000000 | 无效 | 无效 | 失锁处理通过 |

统计窗口均为1.0≤t<11.0秒，采样时刻1.0、1.1、…、10.9，共100个。为检查实际窗口，A运行45秒，B/C运行75秒；窗口外原始数据仍保存，但不混入本表统计。100条静态重复采样用于稳定性和链路检查，不是100次独立物理试验。

## 实际几何与模型检查

- 全站仪光学中心：[-1.9, 5.0, 2.1] m。
- 机身参考点：[0.0, 18.174241288602964, 0.001] m，姿态为零。
- 棱镜安装偏移：[0.0, -5.25, 2.15] m。
- 棱镜世界真值：[0.0, 12.924241288602964, 2.151] m。
- Gazebo实际斜距：8.1489999999999974 m；与8.149 m差异约3.55×10^-15 m。
- 机身X=0，所有实际记录保持静止；无横向摆位、前进和挡板定时进入。
- 本次世界移除heading_motion插件和测试挡板，设备静态属性及安装关系保留。原日常世界与运动插件未修改。
- 206项设备外观/碰撞包络通过巷道三角网格与跨设备检查。范围为本次固定姿态；同设备装配接合不作为故障。全部300条原始角距观测通视，未出现实体遮挡。

## 算法输入与失锁解释

B组phi=[0.70,0.15,0.08,0.04,0.02,0.006,0.003,0.001]，来源为原包demo示例，并非实测PSD。C组采用默认各档1/8占位分布，适配器以phi=None调用上游，保留PHI_PLACEHOLDER。

两组浓度始终300 mg/m³，全光路均匀。原包5个文件与桌面ZIP逐字一致；不改系数、粒径分档、距离缩放及2.95门限。B组tau=1.444230048，status=ok；C组tau=5.651070375>2.95，status=no_lock。C的粗粒径档37.5 mg/m³也超过该档31 mg/m³范围，保留C_OUT_OF_RANGE；最终主失效原因按原包优先级为DUST_NO_LOCK。未放宽门限或外推策略获得有效距离。

A组禁用粉尘，配置中保留300仅为跨组配置对照，不进入模型；GUI显示DUST OFF、浓度None，表示没有使用粉尘浓度。A组原包独立调用值也单独保存，但没有注入观测。

## 测距与定位核对

R_final=R_clean+bias_m，偏差只叠加一次，测角不变。定位节点仅订阅公开角距；ROS图确认未订阅真值、内部理想距离或粉尘诊断。

B组XYZ定位误差为(-0.308997455718, -1.288721261407, -0.008294142233) mm。

- A组三维RMSE：1.89714993611e-12 mm，为浮点数值零。
- B组距离偏置：-1.325273824548 mm。
- B组距离RMSE与最大绝对误差：1.325273824548 mm；固定无噪声条件下各时刻相同。
- B组三维RMSE：1.325273824550 mm。
- B组视线径向投影逐轴最大残差：1.62933902481e-15 m，低于1e-8 m检查标准。
- C组误差统计为空，而非零；无效测距和估计没有冒充当前有效结果。

距离容差、无噪声位置容差、偏差注入、测角保持、失锁输出、严格JSON、frame、ROS订阅隔离、采样覆盖和GUI记录检查均通过。summary.json保留全部统计及失败列表；本轮最终失败列表为空。

## GUI实际检查与修复

实际观察A的有效零误差、B的固定偏差和C的失锁空定位；各组100个统计窗口显示样本逐条与原始观测核对。还检查全程显示误差向量、真值距离和累计样本数/偏置/RMSE。

本轮GUI增加静态工况标题及“R truth / R measured”显示；N=0时明确显示N/A。图中位置为米、误差为毫米，未放大物理位置。

首次A运行GUI启动较慢，1～11秒显示窗口不完整，原记录保存为A_startup_incomplete。运行器现等待measurement_display订阅就绪并完成DDS发现，再启动Gazebo；重跑A窗口完整。该次失败记录未计为通过。实际Gazebo场景已观察；RViz随三组启动，但未另外完成其窗口专项验收，不能据此宣称RViz所有视角通过。

实际窗口截图：screenshots/A_actual_window.png、B_actual_window.png、C_actual_window.png、Gazebo_actual_scene.png。截图采样时刻位于完整运行段，统计表仍只用1～11秒。原生无桌面叠层的面板截图为各组gui/panel_01.png及screenshots/*_native_panel.png。

## 文件与复算

- A/B/C目录：stream.jsonl原始ROS记录、samples.csv完整100行、dust_config.json、world.sdf、run.json、graph.json、runtime.log、process_exit.json、gui日志和实际面板截图。
- upstream_direct.json：原包直接调用的独立参考，非Gazebo测量结果。
- geometry_audit.json：本次静态几何检查；upstream_integrity.json：5个原包文件一致性。
- adapter_tests.txt：9组适配回归测试，含新增默认PSD模式及错误配置拒绝。
- summary.json及summary.csv：完整汇总；gui_visual_evidence.json：实际窗口观察记录。

samples.csv各行含真值斜距、无尘测量、含尘测量、粉尘偏差、注入差值、总误差及平方，另含XYZ真值/估计/误差、角度、浓度、PSD来源、tau、状态和flags。C组仍保存无尘原始角距用于评价，公开含尘观测角距为空。

距离RMSE=sqrt(sum(range_error_squared_mm2)/有效样本数)；三维RMSE=sqrt(sum(position_squared_mm2)/有效样本数)。失测行不参与误差统计。原始记录按整数stamp_ns配对，不插值、不填零。

## 复现命令

在Ubuntu工作区根目录执行。先加载ROS和工作区；修改源码后先构建。OUT必须是新目录。

```bash
cd /home/ll/cave_eval_ws
source /opt/ros/humble/setup.bash
colcon build --base-paths src/coal_heading --packages-select coal_face_sim --cmake-args -DBUILD_TESTING=OFF
source install/setup.bash
OUT="$PWD/lidar_dist_test/v2/$(date +%y_%m%d_%H%M)"
python3 src/coal_heading/scripts/reference_static.py prepare --output "$OUT" --archive /mnt/c/Users/ll/Desktop/dust_bias_api_v2.zip
python3 src/coal_heading/scripts/dust_run.py --case off --config "$OUT/A.json" --world "$OUT/reference_world.sdf" --no-noise --gui --case-title 'A / STATIC 8.149 m' --duration 45 --output "$OUT/A"
python3 src/coal_heading/scripts/dust_run.py --case fixed --config "$OUT/B.json" --world "$OUT/reference_world.sdf" --no-noise --gui --case-title 'B / STATIC 8.149 m' --duration 75 --output "$OUT/B"
python3 src/coal_heading/scripts/dust_run.py --case fixed --config "$OUT/C.json" --world "$OUT/reference_world.sdf" --no-noise --gui --case-title 'C / STATIC 8.149 m' --duration 75 --output "$OUT/C"
python3 src/coal_heading/scripts/reference_static.py audit --output "$OUT"
```

同一ROS域163和Gazebo端口11363不要同时启动多个实例。上面自动审计检查数值；新的实际窗口检查仍应单独记录。

## 工程变更与适用范围

新增scripts/reference_static.py，负责静态世界准备、几何与原包一致性检查和独立审计。dust_run.py增加--world及--case-title，并修复GUI启动门控；measurement_gui.py增加距离显示、静态标题和无样本N/A；dust_model.py升级适配层1.1，新增受约束的use_upstream_default_phi。9组测试已通过，生产节点从install加载。上游算法和场景归档未改动。

本实验验证8.149米参考条件下模型偏差的正确传递与失锁语义。PSD为示例/占位，波长及TS16设备迁移标志保留。没有将这些结果解释为真实仪器测量精度；没有模拟相位波形和真实重捕获过程。

## 上一轮成果迁移

上一轮桌面的粉尘v2接入验收、完整距离表和完整报告已迁入../26_1119_1420；该时间来自上一轮最早完成基本工况的原始日志mtime。迁移后逐文件SHA256一致，原目录已移除。旧对话中的桌面链接不再有效；../26_1119_1420/migration.json记录新旧路径与校验值。没有迁移11月18日GUI原始目录或算法ZIP。
