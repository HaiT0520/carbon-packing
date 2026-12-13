#!/usr/bin/env bash
# Offline tests only. No hardware, ROS graph, CAN or camera acquisition.
set -eo pipefail
cd "$(dirname "$0")/../.."
export LITE_WS="$HOME/Projects/lite_hackthon_repo/lite_ws"
export LITE_GRASP_PKG="$LITE_WS/.dsh/skills/lite-grasp"
source /opt/ros/jazzy/setup.bash
source "$LITE_WS/install/local_setup.bash"
export PYTHONPATH="$HOME/Projects/prime_lite_console:$PWD/scripts/grasp:$LITE_WS/src/lite_abstract_policy_source:$PYTHONPATH"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 PYTHONNOUSERSITE=1
python3 -m pytest -q -p no:cacheprovider -o "markers=contract: vendor contract" scripts/grasp/
# Only this vendor test treats LITE_WS as the skill root.
LITE_WS="$LITE_GRASP_PKG" python3 -m pytest -q -p no:cacheprovider "$LITE_GRASP_PKG"/scripts/test_{flow_gate,finger_line,retract_order}.py
