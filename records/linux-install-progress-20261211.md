# 主控环境下载与安装进度

2026-12-11，本轮仅软件准备，未连接或启动电机。

已完成：
- 两仓库完整克隆至 `/home/zcrcomputer/Projects/lite_hackthon_repo` 和 `/home/zcrcomputer/Projects/PrimeLite-VR-TeleopStudio`；版本见下载目录 repositories.json。
- 黑客松 SHA256SUMS 校验通过，Pinocchio 4.0.0 兼容层就位。
- 1334 个系统包（基础安装计划与补充依赖）全部通过软件源 SHA-256 校验。下载目录 `/home/zcrcomputer/Projects/robot-downloads`。
- APT `--download-only --no-download` 离线完整性检查通过，无需再下载即可执行当前安装计划；计划新装1267包、升级104包、删除0包，新增约3.58 GB。
- Python 依赖缓存完成；独立 python-check 环境安装 MCP/uvicorn/httpx/dcpolicy 并通过导入及 pip check。
- VR `.venv-vr` 已建立，pybind11、pure-python-adb、dcpolicy 导入通过；ROS 尚未安装，因此未构建工作区。
- PICO APK 与 PC-Service 分别通过仓库固定哈希、GitHub release SHA256 校验；PC-Service 已复制至 VR dependencies/device_installers 供安装器复用。Quest APK 随仓库交付。

阻塞：当前 Codex 执行进程的 no-new-privileges 导致 sudo 无法提权。不能在本会话内安装系统软件；需用户在普通 Ubuntu 终端运行：

```bash
bash /home/zcrcomputer/Projects/robot-downloads/install-system.sh
```

该脚本重新校验缓存后请求 sudo，按缓存离线安装并保留 APT 确认提示，输出记录到 system-install.log。尚未配置系统长期 ROS 软件源；安装使用独立缓存的签名源索引。脚本不启动机器人，也不选 DDS 域或写机器人标定。

后续：系统包安装后核对 ROS/依赖，构建两个独立工作区，补齐 MCP 正式运行依赖（已缓存），检查 Pinocchio 动态库与 VR 软件环境。根据实际头显选择是否安装 PICO PC-Service 与编译增强 SDK。用户尚未确认头显型号。不得将本轮下载成功当作 ROS、MCP、遥操或实机验收通过。

日志：preflight.log、vr-check.log、python-install.log、vr-python-install.log、download-verification.json、offline-install-check.log 均位于下载目录。网络超时失败包已通过备用镜像补齐，以最终 download-verification.json（0 错误）为准。
