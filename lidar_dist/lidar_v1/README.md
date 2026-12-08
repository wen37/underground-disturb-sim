> 当前目录：工作区下lidar_dist/lidar_v1。内部MODEL_VERSION保留原发布标识lidar_dist_v1.0；迁移未改变模型公式。

# lidar_v1：师弟相位偏差的距离专用接入版本

## 入口和公式

场景仍调用dust_model.py中的measure()。research模式调用upstream/dust_error.py中DustErrorModel.phase_rel()：q=b*max(C,1e-9)**p，R_out=R_in*(1+q)。默认使用global拟合，b=2.7051130669531122e-08，p=1.460057577157486。bias_m=R_in*q，noise_m=0。

默认只添加距离误差，不调用包含随机丢点的inject_scan。transmission和optical_depth只作诊断，不决定valid。有效输入返回RESEARCH_VALID，与现有CSV和话题诊断兼容。baseline和mock(+0.02米)继续作为对照。随机源参数为兼容旧接口保留，research不使用随机数。

## 输入输出及边界

输入：raw_range_m正有限距离（至30米）、concentration_mg_m3有限非负浓度（至810）、enabled布尔值、rng兼容随机源、mode、可选config。输出Measurement：observed_range_m、valid、state、transmission、optical_depth、bias_m、noise_m。

原始无效测量由场景保留。超范围浓度明确报错，不使用原包的静默截断。对30米输入产生大于30米的偏差输出不裁剪，不新增丢点；下游设备/算法可能有自己的量程过滤，此适配器不模拟该过滤。

低于全局拟合浓度下限约79 mg/m³的结果属于外推。当前20浓度实验仅用于工程验证。上限810来自交接包接口规定，不表示已对项目设备完成标定。师弟原始校准数据尚未独立核验。

## 文件

- dust_model.py：稳定扰动函数入口和距离专用适配。
- model_config.json：默认粒径档及输入范围。
- upstream/：师弟交接包六个原始文件，逐字保留，不直接启动其中的ROS节点。
- test_integration.py：公式一致性、输入边界、版本回退检查。
- integration_backup/：接入前的paths.py和audit_reports.py备份。
- manifest.json：源码摘要和版本信息。

## 默认运行（Ubuntu）

```bash
source /opt/ros/humble/setup.bash
cd ~/cave_eval_ws/src/coal_heading_scene
LIDAR_DIST_VERSION=lidar_v1 python3 runtime/run_experiment.py \
  --mode motion --concentration 20 --gui \
  --output-root /mnt/c/Users/ll/Desktop/lidar_v1_motion
```

未设置LIDAR_DIST_VERSION时默认v1。回退旧模型只将环境变量改为lidar_v0。未来建立lidar_v2后显式指定对应版本。目录名不是自动升级机制：默认版本只有在验证后修改paths.py才改变，不自动选择最大数字。

输出summary.json包含model_file、model_version、主模块SHA256，以及upstream代码和参数SHA256，方便知道每次实验实际用的版本。场景独立观察器通过参数快照复算距离公式，不导入生产适配器。

## 版本约定

每次改变公式或参数来源，建立新版本文件夹并保留旧版。沿用measure/load_config/model_parameters接口。改变公式时必须同步提供对应独立验收规则，不能只改文件夹名就假设通过。保持4个空格缩进和简体中文说明。原始交接代码保留原文以追溯来源。

## 已执行验收

2026-11-15：23项公式、边界与版本选择检查通过。真实ROS/Gazebo静态3秒、C=20、无GUI实验及独立观察器通过。验收目录为桌面lidar_v1_acceptance。此次未重复完整运动实验，也未进行设备物理标定。GUI不会显示粉尘云，微小距离偏差应看CSV中的bias_m和research_range_m。
