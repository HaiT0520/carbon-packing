#!/usr/bin/env bash
# Vendor hardware launch using the validated, pinned model and calibration.
set -e
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /home/zcrcomputer/Projects/lite_hackthon_repo/tools/env.sh
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
exec ros2 launch lite_bringup lite_bringup.launch.py use_fake_hardware:=false mode:=arms_grippers can_interface_left:=can0 can_interface_right:=can1 controller:=modes control_mode:=mit source_names:=lite_move_controller robot_description_file:="$project_root/config/gripper/robot.urdf" calibration_file:="$project_root/config/gripper/calibration.yaml"
