#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
desktop="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
if [[ -z "$desktop" || "$desktop" == "$HOME" ]]; then
    desktop="$HOME/Desktop"
    if [[ -d "$HOME/桌面" ]]; then desktop="$HOME/桌面"; fi
fi
/usr/bin/python3 -I - "$desktop" <<'PY'
from pathlib import Path
import sys,os
base=Path.cwd()
def quoted(path):
    s=str(path).replace('%','%%')
    for c in ('\\','"','`','$'):
        s=s.replace(c,'\\'+c)
    return '"'+s.replace('\\','\\\\')+'"'
data=Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")
icon=data/"icons/hicolor/scalable/apps/prime-lite-console.svg"
icon.parent.mkdir(parents=True,exist_ok=True)
icon.write_bytes((base/"prime.svg").read_bytes())
contents=f"""[Desktop Entry]
Type=Application
Name=Prime Lite 16 轴调试台
Comment=头部与双手三路监控 · 原厂 16 轴使能与双爪调试
Keywords=机器人;双爪;夹爪;监控;摄像头;Prime;Lite;Robot;Camera;
StartupWMClass=prime-lite-console
Exec=/bin/bash {quoted(base/'start.sh')} --panel16
Icon=prime-lite-console
Terminal=false
Categories=Utility;Engineering;
StartupNotify=false
"""
for dest in (data/'applications',Path(sys.argv[1])):
    dest.mkdir(parents=True,exist_ok=True)
    f=dest/'prime-lite-console.desktop'
    f.write_text(contents,encoding='utf8')
    f.chmod(0o755)
    print(f)
PY
if command -v update-desktop-database >/dev/null; then
    update-desktop-database "${XDG_DATA_HOME:-$HOME/.local/share}/applications"
fi
if command -v gio >/dev/null; then
    gio set "$desktop/prime-lite-console.desktop" metadata::trusted true 2>/dev/null || true
fi
echo '桌面若提示不可信，请右键选择「允许启动」。'
