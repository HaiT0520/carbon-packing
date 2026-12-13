#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
app="$PWD"
target="$HOME/Carbon-Face-800/local"
test -r "$target/../face/server.py"
if [[ ! -f "$target/control.original.sh" ]]; then cp -p "$target/control.sh" "$target/control.original.sh"; fi
printf '#!/bin/bash\nexec "%s/launch.sh" "$@"\n' "$app" >"$target/control.sh"
chmod +x "$target/control.sh" "$app/launch.sh"
desktop="$(xdg-user-dir DESKTOP)"
mkdir -p "$HOME/.local/share/applications" "$desktop"
shortcut="$HOME/.local/share/applications/carbon-face-studio.desktop"
cat >"$shortcut" <<EOF
[Desktop Entry]
Type=Application
Name=画屏工作室
Comment=Carbon Face 面屏、触摸互动与装箱联动
Exec="$app/launch.sh" start
Icon=$app/mark.svg
Terminal=false
Categories=Graphics;Utility;
Actions=Panel;Stop;
[Desktop Action Panel]
Name=重开机器人面屏
Exec="$app/launch.sh" panel
[Desktop Action Stop]
Name=关闭工作室和面屏
Exec="$app/launch.sh" stop
EOF
desktop-file-validate "$shortcut"
chmod +x "$shortcut"
cp "$shortcut" "$desktop/"
gio set "$desktop/carbon-face-studio.desktop" metadata::trusted true || true
