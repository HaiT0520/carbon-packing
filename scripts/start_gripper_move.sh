#!/usr/bin/env bash
# Vendor Move launch; hardware must already pass wait_stack_ready.sh.
set -e
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /home/zcrcomputer/Projects/lite_hackthon_repo/tools/env.sh
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
exec ros2 launch lite_move_controller move_controller.launch.py mode:=regular joint_mode:=arms_grippers task_target_format:=tf2 gripper_position:=0.0025 auto_enable:=false urdf_path:="$project_root/config/gripper/robot.urdf"
