#!/usr/bin/env bash
# Starts the MCP/MoveIt service only; does not start the motor hardware stack.
set -e
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /home/zcrcomputer/Projects/lite_hackthon_repo/tools/env.sh
source "$root/.private/robot-mcp.env"
exec ros2 launch lite_mcp_server motion_server.launch.py mcp_host:=127.0.0.1 mcp_port:=8765
