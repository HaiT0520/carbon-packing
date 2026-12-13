#!/usr/bin/env bash
# Start the VR console using team 08's assigned ROS domain.
set -e
source /home/zcrcomputer/Projects/lite_hackthon_repo/tools/domain.env
: "${ROS_DOMAIN_ID:?缺少组内 ROS_DOMAIN_ID}"
exec /home/zcrcomputer/Projects/PrimeLite-VR-TeleopStudio/start_vr.sh "$@"
