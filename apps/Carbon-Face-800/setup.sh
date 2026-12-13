#!/bin/sh
# Ubuntu desktop prerequisites. No global changes unless --install is explicit.
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUTF8=1
mode=${1:---check}
case "$mode" in
  --check|--install|--headless) ;;
  *) echo 'Usage: sh setup.sh [--check|--install|--headless]' >&2; exit 2 ;;
esac
has_chinese() {
    command -v fc-list >/dev/null 2>&1 && [ -n "$(fc-list :lang=zh family)" ]
}
find_browser() {
    for name in google-chrome-stable google-chrome chromium chromium-browser microsoft-edge-stable microsoft-edge /snap/bin/chromium; do
        if command -v "$name" >/dev/null 2>&1 && "$name" --version >/dev/null 2>&1; then
            browser=$(command -v "$name")
            return 0
        fi
    done
    return 1
}
admin() {
    if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi
}
if [ "$mode" = --install ]; then
    if [ ! -r /etc/os-release ]; then echo "无法识别系统，请参考 README.md 手动安装"; exit 1; fi
    . /etc/os-release
    if [ "$ID" != ubuntu ]; then echo "自动安装仅用于 Ubuntu，其他系统请手动安装依赖。"; exit 1; fi
    packages=""
    if ! command -v python3 >/dev/null 2>&1; then packages="$packages python3"; fi
    if ! command -v fc-list >/dev/null 2>&1; then packages="$packages fontconfig"; fi
    if ! has_chinese; then packages="$packages fonts-noto-cjk"; fi
    if ! find_browser && ! command -v snap >/dev/null 2>&1; then packages="$packages snapd"; fi
    if [ -n "$packages" ]; then
        echo "准备通过 Ubuntu 软件源安装缺失的包 $packages"
        admin apt-get update
        # Only the constant package names above are expanded here.
        admin apt-get install -y $packages
    fi
    if ! find_browser; then
        echo "未找到可运行的 Chromium 系浏览器，尝试安装 Chromium Snap"
        admin snap install chromium || { echo "请检查 snapd 或手动安装 Chrome / Chromium 后重新检查。"; exit 1; }
    fi
fi
command -v python3 >/dev/null 2>&1 || { echo "缺少 python3，请运行 sh setup.sh --install"; exit 1; }
python3 -c 'import sys; print(sys.version); sys.exit(0 if sys.version_info >= (3,10) else "需要 Python 3.10 或更新版本")'
python3 check.py
if [ "$mode" = --headless ]; then
    echo "服务和资源已验证，跳过桌面、中文字体和外屏。"
    exit 0
fi
missing=0
if has_chinese; then
    echo "中文字体 $(fc-match -f '%{family}' 'sans-serif:lang=zh-cn')"
else
    echo "缺少 fontconfig 或中文字体，请运行 sh setup.sh --install"; missing=1
fi
if find_browser; then
    "$browser" --version
else
    echo "缺少可用的 Chrome / Chromium / Edge，请运行 sh setup.sh --install"; missing=1
fi
if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    echo "没有图形会话。请登录 Ubuntu 桌面后，在桌面终端启动。"; missing=1
fi
if [ "$missing" != 0 ]; then exit 1; fi
if command -v xrandr >/dev/null 2>&1; then xrandr --listmonitors || true; fi
echo "环境检查通过。用 sh start.sh 启动，然后检查实际外屏。"
