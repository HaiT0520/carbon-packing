#!/usr/bin/env bash
set -eo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
source "$HOME/Projects/lite_hackthon_repo/tools/env.sh" >&2
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST PYTHONNOUSERSITE=1 NO_PROXY=127.0.0.1
unset ROS_STATIC_PEERS
exec /usr/bin/python3 -u -m console.grip_worker
