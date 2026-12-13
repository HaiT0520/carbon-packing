#!/usr/bin/env bash
# Stopped, supported arms only. Switch a known preview instance to exclusive capture.
set -eo pipefail
cd "$(dirname "$0")/../.."
case "$1" in hand_a|hand_b) ;; *) echo 'Choose hand_a or hand_b' >&2; exit 2;; esac
case "${2:-YUYV}" in MJPG|YUYV) ;; *) exit 2;; esac
device="$(python3 scripts/camera_monitor.py status | python3 -c "import sys,json; print(next(c['device'] for c in json.load(sys.stdin)['cameras'] if c['id']==sys.argv[1] and c['online']))" "$1")"
restore_preview() {
    python3 scripts/camera_monitor.py start || return 1
    python3 - <<'PY'
import time,json
from urllib.request import urlopen
for i in range(24):
    with urlopen('http://127.0.0.1:8770/api/status',timeout=2) as r:
        cams=json.load(r)['cameras']
    if len(cams)==3 and all(c['online'] and c['frames']>1 for c in cams):
        print('All previews restored')
        break
    time.sleep(.5)
else:
    raise SystemExit('Preview recovery incomplete')
PY
}
trap 'restore_preview || exit 1' EXIT
python3 scripts/camera_monitor.py stop
timeout 16 python3 scripts/grasp/board_wrist.py "$device" "$HOME/.calib/$1-$(date +%s)" --fmt "${2:-YUYV}"
