#!/bin/sh
set -eu
cd "$(dirname "$0")"
if command -v xrandr >/dev/null 2>&1; then
    xrandr --listmonitors || true
fi
if command -v fc-list >/dev/null 2>&1 && [ -z "$(fc-list :lang=zh family)" ]; then
    echo "未发现中文字体，请在主控安装中文字体后重新打开浏览器。"
fi
exec python3 server.py --open "$@"
