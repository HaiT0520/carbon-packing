#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
unit=prime-lite-ocean-eyes
if [[ ${1:-} == stop ]]; then
    systemctl --user stop "$unit"
    exit
fi
bin="${XDG_RUNTIME_DIR:?}/$unit"
g++ -O2 -std=c++17 main.cpp -o "$bin.new" -lGLEW -lGL -lX11 -lXrandr
mv "$bin.new" "$bin"
if systemctl --user is-active --quiet "$unit"; then systemctl --user stop "$unit"; fi
systemd-run --user --collect --unit="$unit" --working-directory="$PWD" \
  --setenv="DISPLAY=$DISPLAY" --setenv="XAUTHORITY=${XAUTHORITY:-$HOME/.Xauthority}" "$bin"
