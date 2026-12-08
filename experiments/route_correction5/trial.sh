#!/usr/bin/env bash
# 输入工作空间、输出目录、工况和模式，使用构建后的ROS环境运行采集。
set -e
source /opt/ros/humble/setup.bash
source "$1/install/setup.bash"
shift
exec python3 "$(dirname "$0")/run_one.py" "$@"
