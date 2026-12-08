#!/usr/bin/env bash
# 输入工作空间及已采集目录，归档实验源码、实际关联文件、初始备份和构建日志。
set -eu
ws="$1"
out="$2"
src="$(cd "$(dirname "$0")" && pwd)"
dest="$out/复现材料"
mkdir -p "$dest" "$dest/场景源码" "$dest/修改前备份" "$ws/experiments/route_correction5"
for file in install.sh heading_experiment.cpp CMakeLists.txt controller.py run_one.py trial.sh batch.sh evaluate.py export.py workbook.mjs archive.sh; do
    cp "$src/$file" "$dest/"
    cp "$src/$file" "$ws/experiments/route_correction5/"
done
# 禁止colcon将实验快照识别为第二个ROS包。
touch "$ws/experiments/route_correction5/COLCON_IGNORE"
pkg="$ws/src/coal_heading"
for file in config/heading_reference.json config/inclinometer.yaml launch/heading.launch.py scripts/body_position_solver.py scripts/inclinometer.py scripts/dust_observer.py src/total_station_sensor.cpp src/prism_truth.cpp worlds/heading_200m.sdf; do
    cp "$pkg/$file" "$dest/场景源码/"
done
cp "$pkg/config/heading_reference.json" "$dest/"
for folder in "$ws"/scene_backups/experiment5_*; do
    cp -r "$folder" "$dest/修改前备份/"
done
original="$(find "$dest/修改前备份" -mindepth 1 -maxdepth 1 -type d | sort | head -1)"
for file in CMakeLists.txt heading_experiment.cpp; do
    diff -u "$original/$file" "$dest/$file" > "$dest/$file.diff" || test "$?" -eq 1
done
cd "$out"
find runs prechecks 复现材料 -type f -print0 | sort -z | xargs -0 sha256sum > 原始记录与代码.sha256
