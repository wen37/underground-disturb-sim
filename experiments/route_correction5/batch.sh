#!/usr/bin/env bash
# 按开关配对并行启动两个隔离实例，每对完成后再进入下一工况。
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
workspace="${1:?工作空间}"
out="${2:?新批次结果目录}"
for case_id in 0 1 2 3 4 5 6; do
    bash "$here/trial.sh" "$workspace" "$out/C${case_id}_off" "$case_id" off --worker 2 &
    off_pid=$!
    bash "$here/trial.sh" "$workspace" "$out/C${case_id}_on" "$case_id" on --worker 3 &
    on_pid=$!
    off_rc=0
    on_rc=0
    wait "$off_pid" || off_rc=$?
    wait "$on_pid" || on_rc=$?
    if (( off_rc || on_rc )); then exit 1; fi
done
