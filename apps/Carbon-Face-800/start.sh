#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUTF8=1
if [ "${1:-}" = '--headless' ]; then
    shift
    exec python3 face/server.py "$@"
fi
if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    echo "请在 Ubuntu 桌面终端运行。纯服务可用 sh start.sh --headless。"; exit 1
fi
for name in google-chrome-stable google-chrome chromium chromium-browser microsoft-edge-stable microsoft-edge /snap/bin/chromium; do
    if command -v "$name" >/dev/null 2>&1 && "$name" --version >/dev/null 2>&1; then
        BROWSER="$(command -v "$name") --new-window %s"
        export BROWSER
        break
    fi
done
exec sh face/start.sh "$@"
