#!/usr/bin/env bash
# Starts the pinned vendor MCP profile. No hardware enable.
set -e
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /home/zcrcomputer/Projects/lite_hackthon_repo/tools/env.sh
source "$project_root/.private/robot-mcp.env"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
profile="${1:-$project_root/config/gripper/motion_server.yaml}"
exec ros2 launch lite_mcp_server motion_server.launch.py planner:=none enable_moveit_planner:=false params_file:="$profile"
