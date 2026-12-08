#!/usr/bin/env bash
# 从主工作区加载场景；参数透传给 ROS launch。
set -eo pipefail
WORKSPACE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
source /opt/ros/humble/setup.bash
source "$WORKSPACE/install/setup.bash"
export ROS_DOMAIN_ID=157
export GAZEBO_MASTER_URI=http://127.0.0.1:11357
export GAZEBO_MODEL_DATABASE_URI=""
exec ros2 launch coal_face_sim heading.launch.py "$@"
