> 2026-11-26范围说明：该模块计算并注入历史粉尘模型偏差，不是基于回波强度的自适应校正器。默认两路棱镜各用独立适配器，target_id分别来自对应观测；下文单路示例及旧验收结果保留原含义。文档已更新，旧manifest中的文档哈希仅适用于原交付，未改写原清单以冒充旧版本一致。

# 全站仪粉尘测距接口 v2

目录名lidar_v2沿用历史版本管理约定。本版本用于全站仪打机载棱镜的距离偏差研究，不是旧LiDAR逐束扫描模型的直接升级。v0、v1保持原样，浓度标尺和参数不能跨版本混用。

## 文件和接口

- upstream/：dust_bias_api_v2.zip中的5个文件逐字保留。
- dust_model.py：纯Python适配层，依赖NumPy，不依赖ROS或Gazebo。
- model_config.json：正常工程默认关闭粉尘，默认不允许外推或未验证设备迁移。
- test_integration.py：8组公式、输入与失效规则测试，含多个边界子项。
- manifest.json：原包、原始文件、适配层、配置、测试和文档的SHA256；含旧版保护清单。

核心调用：DustAdapter(load_config(config_path)).measure(raw)，返回公开观测与诊断两个字典。公开观测采用字段白名单，不包含ideal_range_m。配置与上游参数由模块目录解析；colcon安装时复制到coal_face_sim/share/coal_face_sim/dust/lidar_v2，不使用软链接。部署后通过ament找到模块，不依赖源码工作目录。

内部raw输入字段：stamp_ns整数纳秒、frame_id=station、target_id=prism_optical_center、units=m,rad、valid、noise、reason、hit、range_m、azimuth_rad、elevation_rad，以及ideal_range_m。range_m可包含已有仪器噪声；ideal_range_m必须为同一采样的理想斜距。

公开观测保留原接口，新增dust诊断字典。最终距离只加一次bias_m，角度不变。另发布/dust/diagnostic；不使用d_sim重复叠加距离。定位和路线判断节点只读观测/估计，不读内部理想距离或Gazebo真值。

## 有效性与外推

phi必须显式给出8个有限非负值，和与1的偏差不得超过1e-8。适配层不静默归一化。浓度非负有限、距离正有限。非法输入、NaN或非法最终测距不会形成有效观测，JSON中使用null而非NaN/Infinity。

状态原因：OCCLUDED、DUST_NO_LOCK、DUST_INPUT_MISSING、DUST_INPUT_INVALID、DUST_MODEL_INVALID、DUST_OUT_OF_DOMAIN。实体遮挡是最终观测的优先原因，同时保留粉尘诊断中的次要原因。粉尘no_lock优先于其外推策略诊断，domain_rejected单独记录。无效时三个角距字段全部为null，定位position=null，路线UNKNOWN。

policy分别控制allow_range_scaling、allow_concentration_extrapolation、allow_unverified_psd、allow_device_transfer。联调配置只明确允许距离缩放、示例PSD和未验证设备迁移；浓度外推仍拒绝。status=ok不等于完成标定，必须同时查看flags和PSD来源。

psd_source.kind支持placeholder/example/literature/measured，reference必须非空。当前联调采用upstream/demo.py的phi_fine示例：0.70/0.15/0.08/0.04/0.02/0.006/0.003/0.001，不宣称实测。

## 浓度定义

fixed模式使用concentration_mg_m3；sequence模式使用segments的start_s、end_s、concentration_mg_m3。区间左闭右开，时间来自观测stamp_ns，禁止用墙钟。无匹配区间或缺值为DUST_INPUT_MISSING，多区间重叠或非法浓度为DUST_INPUT_INVALID。可选valid_until_s用于显式过期。算法无累计状态，时钟回退后自动按原仿真时刻重新选段。

这是整条测量光路采用均匀浓度的研究假设，没有实现三维输运或局部尘源到光路的映射。

## 运行

在Ubuntu工作区执行：

```bash
source /opt/ros/humble/setup.bash
colcon build --packages-select coal_face_sim
source install/setup.bash
```

日常无粉尘基线：

```bash
bash src/coal_heading/run_scene.sh
```

启用固定100mg/m³示例配置：

```bash
bash src/coal_heading/run_scene.sh dust_config:="$(pwd)/src/coal_heading/config/dust/fixed.json"
```

切换浓度序列，将fixed.json换为sequence.json；关闭粉尘，重启时不传dust_config，或指定off.json。必须停止前一次同ROS域/同Gazebo端口的实例后再启动，不能同时启动多个公开观测发布者。旧LIDAR_DIST_VERSION环境变量不控制当前全站仪新入口。

以下为历史专用实验命令，参数已静态核对；当前布局适配未重新运行验证，不作为默认场景的一键验收：

```bash
python3 src/coal_heading/scripts/dust_run.py --case off --output ./experiments/dust_off_$(date +%Y%m%d_%H%M%S)
python3 src/coal_heading/scripts/dust_run.py --case zero --output ./experiments/dust_zero_$(date +%Y%m%d_%H%M%S)
python3 src/coal_heading/scripts/dust_run.py --case fixed --no-noise --output ./experiments/dust_fixed_$(date +%Y%m%d_%H%M%S)
python3 src/coal_heading/scripts/dust_run.py --case sequence --gui --output ./experiments/dust_gui_$(date +%Y%m%d_%H%M%S)
```

输出目录必须不存在。--reset-at 25执行同进程仿真时间回退；--duration默认为102秒。--config可指定独立配置文件，完整配置随结果保存。测试使用domain163/端口11363，边界ROS测试使用domain164；同一测试端口不要并行运行。所有生产节点从install目录运行。

序列工况：0–12秒100mg/m³，12–18秒700mg/m³，18–90秒100mg/m³，90–94秒700mg/m³，94秒后100mg/m³。实体挡板91–96秒遮挡。700mg/m³仅为跨越模型门限的测试输入，不是现场浓度结论。机身运动仍沿用已有验收轨迹，包括左右±0.1米与前进5米，阶段切换不是连续真实挖掘。

## 历史v2验收方法（专用轨迹，非默认双棱镜场景验收）

先运行upstream/self_check.py和test_integration.py。dust_ros_boundary.py对安装后的节点执行11个真实ROS接口边界工况。dust_audit.py不导入生产适配器，按原JSON系数独立复算距离偏差，再用独立角距坐标式和径向误差关系评价实际日志。

通过标准：关闭/零浓度在共同时间戳的数值与基线完全相同；距离公式残差≤1e-12m；无噪声径向位置误差残差≤1e-10m；无效消息均为null；固定观察窗口1.0–99.9秒990个时刻全部配对；公开观测仅dust_observer一个发布者；定位/路线节点不订阅真值或内部观测；GUI显示及累计统计与同时间戳日志一致；重启与时钟回退后相同输入产生相同输出，GUI统计重新从1累计。

stream.jsonl包含raw、observation、diagnostic、estimate、route、truth和body，逐消息包含run和stamp_ns。各话题按自身时间回退识别代次；GUI依据/clock重置。原始理想距离只在内部raw/评价日志，未泄漏到公开观测与估计。run.json、graph.json、dust_config.json、world.sdf与runtime.log记录可复现条件。噪声随机种子20261118，量级及调用次序沿用原传感器。

## 物理边界与待确认事项

- 本包标定参考8.149米、685.7nm手持测距仪；向TS16棱镜模式及远距离迁移未经验证。WAVELENGTH_PLACEHOLDER与DEVICE_TRANSFER_UNVERIFIED必须保留。
- tau_single>2.95是模型规定的失测门限，不是TS16已证实的失锁门限。
- 分档独立叠加及距离线性缩放是模型假设；缺少混合尘和长距离验证。
- 180–212μm及250μm以上颗粒未完整覆盖，需算法作者明确总浓度/PSD质量口径，不擅自补齐。
- 仅在继续采用该历史模型开展正式研究时，需核实原始资料、PSD、门限及光路依据；补齐旧论文复现不作为新毕设前置任务。
- 当前路线换算依赖固定已知机身姿态。粉尘只扰动距离，不提供测角扰动、六自由度姿态、真实光学跟踪或纠偏控制。
