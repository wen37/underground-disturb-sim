#!/usr/bin/env bash
# 从新终端复现最终工程检查；交付目录由调用者传入，结果使用新的运行目录。
set -eo pipefail
WORKSPACE_ROOT="${CAVE_WORKSPACE:-$HOME/cave_eval_ws}"
LIDAR_DELIVERY="${1:?请传入交付目录}"
RUN_ROOT="$LIDAR_DELIVERY/final_reproduction_$(date +%Y%m%dT%H%M%S)"
mkdir -p "$RUN_ROOT"
exec > >(tee "$RUN_ROOT/reproduction.log") 2>&1
# ROS环境脚本依赖可为空的变量，加载后才开启未定义变量检查。
source /opt/ros/humble/setup.bash
set -u
# 独立数学、几何、路径与ROS异常分支先行验证。
cd "$WORKSPACE_ROOT/lidar_dist"
python3 -m unittest test_dust_model -v
python3 run_fixed_distance.py --output-root "$RUN_ROOT/fixed"
cd "$WORKSPACE_ROOT/src/coal_heading_scene"
python3 -m unittest discover -s tests -v
python3 runtime/tests/test_path_model.py
python3 runtime/tests/test_adapter_invalid.py
python3 runtime/scene_validator.py --output-root "$RUN_ROOT"
# 完整记录静止、运动、固定浓度、分区及零浓度，每次独立启动隔离仿真。
python3 runtime/run_experiment.py --mode both --concentration 20 --output-root "$RUN_ROOT/fixed20"
python3 runtime/run_experiment.py --mode both --output-root "$RUN_ROOT/zones"
python3 runtime/run_experiment.py --mode static --concentration 0 --output-root "$RUN_ROOT/zero"
# 每个本次结果目录独立复算；通配符只限定到本次唯一运行根目录。
python3 runtime/audit_reports.py "$RUN_ROOT"/*/results/*
printf 'REPRODUCTION_COMPLETE %s\n' "$RUN_ROOT"
