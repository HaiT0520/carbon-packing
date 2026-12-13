#!/usr/bin/env bash
# Read-only software checks; no ROS nodes, SDK initialization, or device access.
set -e
bash /home/zcrcomputer/Projects/lite_hackthon_repo/tools/check_build.sh
bash --noprofile --norc -c '
source /home/zcrcomputer/Projects/PrimeLite-VR-TeleopStudio/bar_teleop/bar_teleop_vr/scripts/env.sh
"$LITE_VR_PY" /home/zcrcomputer/Projects/PrimeLite-VR-TeleopStudio/bar_teleop/bar_teleop_vr/scripts/check_env.py --device both
'
python3 -m pip check
PYTHONNOUSERSITE=1 /home/zcrcomputer/Projects/PrimeLite-VR-TeleopStudio/.venv-vr/bin/python -m pip check
