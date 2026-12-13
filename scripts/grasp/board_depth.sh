#!/usr/bin/env bash
# Uses the existing 8770 RGB stream and the RealSense depth sensor only.
set -eo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
mkdir -p "$HOME/.calib"
dir="$(mktemp -d "$HOME/.calib/scale-XXXXXXXX")"
echo "$dir"
cd "$dir"
lib=/opt/ros/jazzy/lib/x86_64-linux-gnu
g++ -std=c++17 -I/opt/ros/jazzy/include "$root/scripts/grasp/depth.cpp" -L"$lib" -Wl,-rpath,"$lib" -lrealsense2 -o depth
curl -fsS --max-time 2 http://127.0.0.1:8770/snapshot/head -o before.jpg
timeout 12 ./depth > calib.txt
curl -fsS --max-time 2 http://127.0.0.1:8770/snapshot/head -o rgb.jpg
OPENBLAS_NUM_THREADS=1 python3 "$root/scripts/grasp/charuco_scale.py" "$dir" | tee scale.json
