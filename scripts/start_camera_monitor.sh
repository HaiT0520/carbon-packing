#!/usr/bin/env bash
set -euo pipefail
TASK_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python3 "$TASK_ROOT/scripts/camera_monitor.py" start
if [[ "${1:-}" != "--no-browser" ]]; then
    xdg-open http://127.0.0.1:8770/ >/dev/null 2>&1 &
fi
