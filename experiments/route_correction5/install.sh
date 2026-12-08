#!/usr/bin/env bash
# 在目标工作空间备份原文件、安装实验插件并编译。
set -e
workspace="${1:?需要指定工作空间}"
stage="$(cd "$(dirname "$0")" && pwd)"
cd "$workspace"
pkg=src/coal_heading
backup="scene_backups/experiment5_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$backup"
cp "$pkg/src/heading_experiment.cpp" "$pkg/CMakeLists.txt" "$backup/"
cp "$stage/heading_experiment.cpp" "$pkg/src/"
cp "$stage/CMakeLists.txt" "$pkg/"
source /opt/ros/humble/setup.bash
colcon build --base-paths src/coal_heading --packages-select coal_face_sim --parallel-workers 1 > "$backup/build.log" 2>&1 || { tail -60 "$backup/build.log"; exit 1; }
tail -5 "$backup/build.log"
