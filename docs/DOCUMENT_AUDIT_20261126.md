# 文档核查记录（2026-11-26）

## 范围和证据

本次访问Ubuntu22实际/home/ll/cave_eval_ws，读取工作空间AGENTS.md；没有使用Windows历史快照替代当前文件。107份说明候选已读取并分类，详见[audit清单](audit_20261126/inventory.json)。CMakeLists.txt和AGENTS.md作为只读依据；第三方upstream/vendor、旧模型、场景归档、备份、历史实验及机器日志保留原文。build/install/log不直接编辑。历史结果中外部桌面路径未逐一验证，不承诺旧命令当前可直接复现。

维护文档按源码、配置、launch和安装规则核查。无须变更的INCLINOMETER.md保留。历史GUI和静态粉尘报告只加适用范围提示，不修改数值和失败记录；其余历史说明通过CURRENT_STATUS统一索引。旧资源的采煤场景README不作为当前掘进默认说明。

## 主要差异

| 原说明 | 实际证据 | 修改结果 |
|---|---|---|
| README测站Y=5、机身Y=30、旧棱镜杆臂 | heading_reference.json与当前world、configure_dual_scene.py为Y=60/85及新双棱镜 | 当前说明链接到统一配置和布置表 |
| 只运行build_heading.py重建 | configure_dual_scene.py写入双棱镜、测站、路线配置 | 完整三步重建；提示会重写预设配置，不为普通构建自动执行 |
| 双棱镜文档称尚无联合定位 | heading.launch.py已启动body_position_solver及inclinometer | 更新当前能力，区别模拟倾角与硬件接入 |
| 路线(0,30)至(0,50)、旧杆臂 | heading_route.json为(0,85)至(0,105)及新杆臂 | 更正当前配置说明；历史实验不改 |
| 单棱镜旧验收混在当前入口 | acceptance_check.py专用轨迹；双棱镜说明另有scene_validator | 标明历史范围，不把几何校验当成完整接口验收 |
| lidar_v1写当前默认 | launch加载安装的lidar_v2，enabled=false | 标注v1为旧入口默认，当前为v2且关闭 |
| 旧粉尘复现待办像必做任务 | 用户新题目及当前模型调用 | 新增新题目与能力边界，旧复现仅历史资料 |
| 新终端话题检查缺ROS域说明 | run_scene.sh固定ROS_DOMAIN_ID=157 | 补充环境与ROS域前提 |

## 当前入口与验证

推荐启动、构建、重建、接口和结果路径见[工作空间README](../README.md)及[当前能力](CURRENT_STATUS.md)。默认启动命令没有发现冲突。修改的是文档，不是已冻结的发布版本；精确代码版本可用配置/源码哈希与实验快照追踪，未执行GitHub操作。

实际执行：bash -n启动脚本通过；加载ROS和安装环境后ros2 launch --show-args成功，未启动Gazebo；scene_validator仅做当前文件几何检查，结果随本记录保存。源码/安装config、launch、world、已有安装脚本及v2 Python/JSON逐字节比较详见verification.json。未比较插件二进制与编译来源，不据此声明全安装一致。

未运行：完整Gazebo、GUI视觉、双棱镜在线采集、随机噪声/异步/补偿/纠偏及历史粉尘实验。因此本次不能给出当前全平台验收通过结论。

## 未确认与代码事项

- 回波强度：当前total_station_sensor.cpp输出与dust_model公开白名单未提供该字段；默认链路未发现基于强度的自适应校正器。此结论不外推为所有历史资源都没有intensity字符串。
- 历史独立实验结果没有重算，存在目录不等于当前版本可复现或验收通过。
- 生成器包含硬编码预设坐标，执行时会改配置；本次没有执行，没有修改其实现。
- 文档更新后，旧manifest文档哈希及install中的文档副本可能不再对应当前源文档；原清单保留为交付证据，没有改写以伪装一致。
- 本次备份保存了修改过程中的文档副本；部分文件经过两步修改，originals可能是首步修改后的中间版本，不应视为完整原始快照。inventory保留首次读取哈希。

## 修改文件

- `README.md`
- `docs/CURRENT_STATUS.md`
- `lidar_dist/README.md`
- `lidar_dist/lidar_v2/README.md`
- `src/coal_heading/BODY_POSITION.md`
- `src/coal_heading/DUAL_PRISM_SCENE.md`
- `src/coal_heading/DUST_V2.md`
- `src/coal_heading/GUI_ACCEPTANCE.md`
- `src/coal_heading/PRISM2_INTERFACE.md`
- `src/coal_heading/README.md`
- `src/coal_heading/REFERENCE_STATIC.md`
- `src/coal_heading/ROUTE_MONITOR.md`
- `docs/DOCUMENT_AUDIT_20261126.md`及`docs/audit_20261126/`审计附件。

## 检查汇总

- 新博士论文可通过WSL挂载路径访问：True；本次未重新精读论文。
- 比较安装文件50项，差异或缺失0项；详见附件。
- 已修改文档相对Markdown链接未解析项：0。
- 几何检查摘要：`{"scene_validator.json": {"passed": true, "world": "/home/ll/cave_eval_ws/src/coal_heading/worlds/heading_200m.sdf", "world_sha256": "9e5b6a2ed78f239f44e2a2edb2cb8e07848e9648d04a1c41942f06675f62f27d", "horizontal_spacing_m": 1.1999999999999997, "front_height_above_rear_m": 0.5, "baseline_m": 1.2999999999999998, "scope": "实际SDF全部设备视觉/碰撞包围盒与真实巷道三角网格；Y=85至90米连续直线扫掠；通视每5厘米采样，共303条光路"}}`。
