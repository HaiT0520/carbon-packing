#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
base=http://127.0.0.1:18765
units=(carbon-face-panel carbon-face-studio carbon-face-server)
active(){ systemctl --user is-active --quiet "$1.service"; }
stop_unit(){ if active "$1"; then systemctl --user stop "$1.service"; fi; }
run_unit(){
    local name=$1
    shift
    if active "$name"; then return; fi
    systemd-run --user --collect --unit="$name" --working-directory="$PWD" \
        --setenv="DISPLAY=$DISPLAY" --setenv="XAUTHORITY=${XAUTHORITY:-$HOME/.Xauthority}" \
        --setenv=PYTHONUNBUFFERED=1 --setenv=PYTHONDONTWRITEBYTECODE=1 "$@"
}
health(){
    curl --noproxy '*' -fsS --max-time 2 "$base/api/state" 2>/dev/null |
      python3 -c 'import sys,json; d=json.load(sys.stdin); print("模式",d["control"]["mode"],"表情",d["live"]["face"])' 2>/dev/null
}
server(){
    if ! active carbon-face-server; then
        if ss -H -ltn 'sport = :18765' | grep -q .; then
            echo "18765 已被其他进程使用，未启动重复服务。" >&2; exit 1
        fi
        run_unit carbon-face-server /usr/bin/python3 "$PWD/hub.py"
    fi
    for i in {1..30}; do if health; then return; fi; sleep .1; done
    echo '服务未就绪，请查看 journalctl --user -u carbon-face-server' >&2; exit 1
}
studio(){
    run_unit carbon-face-studio /usr/bin/google-chrome --no-first-run --no-default-browser-check \
        --user-data-dir="$HOME/.local/share/carbon-face-800/studio" --disable-background-networking \
        --window-position=45,45 --window-size=1270,815 --app="$base/studio"
}
panel(){
    if active prime-lite-ocean-eyes; then echo '旧眼睛程序仍在运行，请先退出旧画面。' >&2; return 1; fi
    GDK_SCALE=1 GDK_DPI_SCALE=1 GDK_BACKEND=x11 /usr/bin/python3 panel.py --probe || return 1
    run_unit carbon-face-panel /usr/bin/env GDK_SCALE=1 GDK_DPI_SCALE=1 GDK_BACKEND=x11 /usr/bin/python3 "$PWD/panel.py" "$@"
    sleep .7
    active carbon-face-panel
}
case "${1:-start}" in
    start)
        server
        if systemctl --user show carbon-face-panel.service -p ExecStart --value 2>/dev/null | grep -q -- '--check'; then
            stop_unit carbon-face-panel
        fi
        if ! panel; then echo "未加载 HDMI，继续打开工作室"; fi
        studio ;;
    panel) server; stop_unit carbon-face-panel; panel ;;
    check) server; stop_unit carbon-face-panel; panel --check ;;
    studio) server; studio ;;
    stop) for u in "${units[@]}"; do stop_unit "$u"; done ;;
    status) for u in "${units[@]}"; do printf '%s ' "$u"; systemctl --user is-active "$u" || true; done; health ;;
    *) echo 'control.sh [start|stop|status|panel|studio|check]' >&2; exit 2 ;;
esac
