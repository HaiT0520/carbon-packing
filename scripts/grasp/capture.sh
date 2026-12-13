#!/usr/bin/env bash
# Snapshot only. Use the existing colour monitor; the helper opens depth only.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
base="$root/output/grasp"
mkdir -p "$base"
dir="$(mktemp -d "$base/table-$(date +%Y%m%d-%H%M%S)-XXXX")"
lib=/opt/ros/jazzy/lib/x86_64-linux-gnu
cd "$dir"
printf '%s\n' "$dir"
g++ -std=c++17 -I/opt/ros/jazzy/include "$root/scripts/grasp/depth.cpp" -L"$lib" -Wl,-rpath,"$lib" -lrealsense2 -o depth
curl -fsS --max-time 2 http://127.0.0.1:8770/snapshot/head -o before.jpg
timeout 12 ./depth > calib.txt
curl -fsS --max-time 2 http://127.0.0.1:8770/snapshot/head -o rgb.jpg
OPENBLAS_NUM_THREADS=1 python3 "$root/scripts/grasp/table.py" "$dir" | tee scene.json
