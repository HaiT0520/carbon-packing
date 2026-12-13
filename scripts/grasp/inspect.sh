#!/usr/bin/env bash
# Always isolated offline output. No ROS node, CAN access or control client.
set -eo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
input="$(realpath "$1")"
snapshot="$(realpath "$2")"
cd "$root"
source /opt/ros/jazzy/setup.bash
export OPENBLAS_NUM_THREADS=1 PYTHONNOUSERSITE=1
export PYTHONPATH="$HOME/Projects/prime_lite_console:$root/scripts/grasp:$PYTHONPATH"
mkdir -p output/grasp
out="$(mktemp -d "$root/output/grasp/review-$(date +%Y%m%d-%H%M%S)-XXXX")"
echo "$out"
cp "$input"/{rgb.jpg,calib.txt,depth.raw} "$out/"
cp "$snapshot" "$out/reference.json"
L=/opt/ros/jazzy/lib/x86_64-linux-gnu
g++ -std=c++17 -O2 scripts/grasp/retime.cpp -I/opt/ros/jazzy/include -L"$L" -Wl,-rpath,"$L" -lruckig -o "$out/retime"
python3 scripts/grasp/review.py "$out" "$out/reference.json" --samples 160
python3 scripts/grasp/plot.py "$out"
python3 - "$out" <<'PY'
import json, math, sys
from pathlib import Path
from segment import Segment
d = Path(sys.argv[1])
scene = json.loads((d/'review.json').read_text())['scene']
s = Segment(d/'reference.json', scene, d/'retime')
q = {k:v['position'] for k,v in s.initial.items()}
target = {k:q[k]+math.radians(v) for k,v in [('left_shoulder_pitch',2.5),('left_elbow_pitch',-4)]}
test = s.verify(q, target)
(d/'short-segment.json').write_text(json.dumps(test, indent=2))
print(json.dumps(test, indent=2))
PY
