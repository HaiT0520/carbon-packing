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


## 用户完成系统安装后的构建结果

- 用户已在普通终端完成 install-system.sh，系统 ROS 2 Jazzy 已安装。
- 黑客松 `tools/check_deps.sh` 通过；`tools/build.sh --executor sequential` 完成 16 包；Pinocchio 4.0.0 兼容软链设置完成；`tools/check_build.sh` 全通过。
- 自动控制栈使用系统 Python，MCP requirements 与 dcpolicy 已从缓存安装到用户 site-packages；补齐 cffi 后 `python3 -m pip check` 通过。加载 ROS 工作区后 `service_as_policy.node`、mcp、uvicorn、dcpolicy 导入通过。
- VR `build_vr.sh` 完成 13 包；固定 `.vr_ros_env` 指向 system /opt/ros/jazzy。正确加载 VR 自己的环境后动态库未解析依赖为 0。
- VR `check_env.py --device both` 仅 1 项失败：xrobotoolkit_sdk 缺失。其余 ROS、运动学原生扩展、消息、入口、Quest 客户端与 APK 校验通过。PICO PC-Service 未安装，因此其增强 SDK 尚未构建。
- 未启动 ROS 节点、真机、CAN 扫描或机器人运动。DDS 域号、实际 CAN 绑定与标定仍待接入阶段配置。
- PICO 若需要使用：用户先在普通终端执行 `sudo apt install /home/zcrcomputer/Projects/robot-downloads/XRoboToolkit_PC_Service_1.0.0_ubuntu_24.04_amd64.deb`；之后由 Codex 在 .venv-vr 编译随仓库 SDK 并重跑只读自检。
- 本轮日志位于 robot-downloads：build-hackathon.log、build-vr.log、check-build-final.log、vr-check-final.log、mcp-runtime-install.log。


## 最终 SDK 与配置交付

PICO PC-Service 已由用户安装，增强 SDK 1.0.2.post2 编译安装成功。VR both 自检 0 项失败，两个正式 Python 环境 pip check 通过。组08 DDS域18已配置，提供项目 start_vr.sh 包装入口及本机机器人 MCP 启动入口（服务未启动）。PhysBrain 私有配置及 Codex 条目已保存并验证解析；TCP可连接，HTTP/MCP遭连接重置，鉴权和推理未验收。完整用途、使用方法、包版本及待办见 docs/Ubuntu主控端安装交付与使用.md。
