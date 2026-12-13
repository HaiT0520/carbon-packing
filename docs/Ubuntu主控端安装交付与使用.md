# Ubuntu 主控端安装交付与使用

交付日期：2026-12-11。项目：Carbon Packing / CarbonLargeModel，第 08 队。

## 验收结论

本机软件构建与依赖检查通过：自动控制工作区 16 个包，VR 工作区 13 个包，PICO 增强 SDK 已编译。VR 同时按 PICO/Quest 两条路线检查，0 项失败；两个正式 Python 环境的 pip check 均通过。未启动真机、电机、扫描或标定；软件验收不代表机械臂、相机和头显实机验收。

PhysBrain 已配置，但远端调用尚未通过：`本队私有服务地址` TCP 连接成功，HTTP `/healthz` 与 MCP 请求出现连接重置（ReadError / Connection reset by peer），尚未验证鉴权、工具发现及图片定位。需现场网络或服务方确认端点可提供 HTTP/MCP；当前证据不能断言是 token 错误。

## 文件在哪里

| 路径 | 内容 |
| --- | --- |
| `/home/zcrcomputer/物理智能黑客松` | Carbon Packing 项目资料、交付文档、使用脚本、私有凭据 |
| `/home/zcrcomputer/Projects/lite_hackthon_repo` | 自动控制、MCP、MoveIt、相机工作区；构建产物在 `lite_ws/install` |
| `/home/zcrcomputer/Projects/PrimeLite-VR-TeleopStudio` | 遥操操作台；构建产物在 `install-vr`，Python 在 `.venv-vr` |
| `/home/zcrcomputer/Projects/robot-downloads` | 已校验安装缓存、安装脚本、构建和验收日志；`python-check` 仅为下载阶段的临时验证环境 |

ROS 工作区保留在英文路径，业务资料仍在中文项目目录。不要把两个工作区的同名 ROS 包合并，也不要在同一终端叠加两份工作区环境。

## 安装的软件及用途

| 软件 / 组件 | 用来做什么 | 如何使用 |
| --- | --- | --- |
| ROS 2 Jazzy Desktop | 节点通信、消息、服务、launch、RViz；主控基础 | 在工作终端加载下文对应环境；`ros2 pkg list` 查看包 |
| colcon、rosdep、CMake、GCC/G++、Python 开发包 | 构建工作区、管理依赖、编译 SDK | 更新源码后运行对应仓库 `build.sh` / `build_vr.sh`；没有设置自动升级 |
| ros2_control / controllers | 驱动接口、关节状态、控制器管理 | 由 `lite_bringup` 启动；真机阶段需先完成 CAN 绑定与标定 |
| `lite_driver`、`lite_bridge`、`lite_controller` | SocketCAN 电机驱动、指令来源仲裁及底层控制 | 随完整工作区构建；通过操作台或经核对的 bringup 流程使用，不独立随意启动两份 |
| `lite_calibration` | 双臂、夹爪标定及参数转换 | VR 操作台中完成本机标定；实际关节需要现场人员操作 |
| `lite_move_controller`、IK、Pinocchio | 运动学/动力学、运动目标处理 | 自动控制路线使用；兼容层已解决预编译库需要的 Pinocchio 4.0.0 与系统 4.1.0 差异 |
| MoveIt 2、Pick-IK、`lite_moveit2` | 位姿规划、运动学和机器人配置 | 由 MCP launch 或配套 launch 调用；全局规划需 `move_group`，不代表已完成工位碰撞模型 |
| `lite_mcp_server`、mcp、uvicorn、dcpolicy、Pillow | 将机器人状态、取图及运动接口提供给 Agent | 下文 `start_robot_mcp.sh`；本轮只配置并验证导入，服务未运行，未 arm |
| `lite_frame_service`、usb_cam、RealSense ROS 驱动、OpenCV、FFmpeg、V4L 工具 | USB 相机取图、D435i 深度和图像处理 | 连接相机后用 ROS 相机 launch；彩色相机和 RealSense 深度分别验收 |
| RViz 2、URDF / TF 工具 | 显示机器人模型、坐标系、状态 | VR 操作台选择仿真并打开 RViz；模型显示成功不等于真机标定正确 |
| PrimeLite-VR-TeleopStudio v2.2.0 | 网页/Tk 操作台、CAN 绑定、扫描、标定、遥操 | 下文项目 `start_vr.sh` 包装入口；网页默认本机端口 8766 |
| XRoboToolkit PC-Service 1.0.0.0 | 接收 PICO 头显/手柄数据的电脑端服务 | 已安装在 `/opt/apps/roboticsservice`；由 VR 的 PICO 连接流程使用 |
| xrobotoolkit-sdk 1.0.2.post2 | VR Python 访问 PICO 原生服务的增强快照接口 | 已在 `.venv-vr` 编译安装；只读自检已验证 SNAPSHOT API，不需要手动 import 后 init |
| ADB、pure-python-adb、头显 APK | USB 授权、隧道、头显应用部署；Quest 输入接收 | 在头显打开开发者模式、允许 USB 调试后，从操作台连接；APK 已缓存，未安装到实际头显 |
| can-utils、iproute2 | 查看 CAN 接口与总线状态 | 软件已安装；`ip -details link show type can` 只查看接口。实际 CAN 配置使用操作台流程 |
| PhysBrain MCP 客户端、httpx | 访问本队远端视觉定位服务 | `scripts/physbrain_check.py` 或已配置的 Codex `physbrain`；当前远端连接未通过 |

Ubuntu 24.04.4、系统 Python 3.12.3、Git 和 Codex 是本机原有基础，本轮主要新增/更新 ROS 及其依赖。未部署本地 PhysBrain 权重、CUDA 推理栈、训练系统或 Docker。

完整系统包及准确版本见 [系统软件清单](../records/installed-system-packages-20261211.tsv)。Python 可见环境快照见 [主控 Python](../records/installed-python-main-20261211.txt) 和 [VR Python](../records/installed-python-vr-20261211.txt)；快照包含既有依赖，不表示每一项都由本轮新增。

## 日常使用

### 1. 检查本机软件

```bash
cd /home/zcrcomputer/物理智能黑客松
bash scripts/check_robot_software.sh
```

该脚本检查构建产物、动态库、消息、入口和 Python 依赖，不启动 ROS 节点、SDK 会话或访问机器人。远端 PhysBrain 单独检查，避免将服务断网误报为本机软件损坏。

### 2. 打开 VR 操作台

```bash
cd /home/zcrcomputer/物理智能黑客松
bash scripts/start_vr.sh web
```

浏览器地址：`http://127.0.0.1:8766/`。Tk 界面改为 `bash scripts/start_vr.sh gui`。VR 入口和自动控制入口共用 `~/Projects/lite_hackthon_repo/tools/domain.env` 中的组内域号。

先选择正确头显型号、连接方式，完成头显 USB 调试授权；先用仿真模式验证手柄输入和 RViz。真机阶段按操作台顺序记录左右 USB-CAN 串号、准备总线、扫描电机、完成或核对本机标定。当前不预填 CAN 串号、关节零位或夹爪行程。

### 3. 自动控制工作区

在单独的新终端加载：

```bash
source /home/zcrcomputer/Projects/lite_hackthon_repo/tools/env.sh
```

CarbonLargeModel 是第 8 组，按比赛开发包的映射使用 `ROS_DOMAIN_ID=18`。新 Bash 终端在未指定域号时从 `~/Projects/lite_hackthon_repo/tools/domain.env` 读取默认值，只加载域号。已打开的终端可用 `source ~/Projects/lite_hackthon_repo/tools/domain.env` 刷新，再用 `echo "$ROS_DOMAIN_ID"` 核对。同组其他主控和开发机也应使用域号 18。

相机接好后，彩色单帧服务的入口是：

```bash
ros2 launch lite_frame_service frame_server.launch.py
```

D435i 深度服务入口是 `ros2 launch lite_realsense realsense_head.launch.py`，MCP 还需按上游说明选择 `head_camera:=realsense`。此处仅交付入口，未连接相机验证，也不要未经核对同时启动争抢同一设备的两份驱动。

机器人 MCP 服务入口：

```bash
bash /home/zcrcomputer/物理智能黑客松/scripts/start_robot_mcp.sh
```

该入口加载组 8 环境和本机机器人服务 token，绑定 `127.0.0.1:8765`，地址为 `http://127.0.0.1:8765/mcp`。它启动 MCP/默认 MoveIt 规划服务，不负责启动电机硬件栈；缺少硬件状态时不能据此宣称机器人可执行。机器人服务 token 与 PhysBrain 队伍 token 不同。

真机 bringup、使能与动作运行需在 CAN、标定及现场状态核对后进行。本次没有为 Codex 自动加入带运动能力的机器人 MCP 服务。

### 4. 使用 PhysBrain

```bash
cd /home/zcrcomputer/物理智能黑客松
python3 scripts/physbrain_check.py
```

脚本从 `.private/physbrain.json` 读取地址和 token，执行完整 MCP 初始化、工具发现和 `pb_capabilities`。不把 token 打印或放到命令行。

远端恢复后，图片定位示例：

```bash
python3 scripts/physbrain_check.py \
  --image PhysBrain/demo/examples/shelf_mugs.png \
  --target 'a mug'
```

图片会发给本队 PhysBrain 服务，结果写入 `output/physbrain/`。需检查标注图是否指对目标；二维像素点还需要深度或标定转换，不能直接作为机械臂坐标。

Codex 的 `physbrain` MCP 配置已保存，并限制到 `pb_capabilities`、`pb_locate` 两个工具。原配置已备份；配置文件与凭据文件权限均为 600。按 [Codex 官方 MCP 配置说明](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)，在设置的 MCP 列表中重启该连接以重新加载，再查看连接状态。配置解析已通过，但远端 MCP 握手尚未成功，重启客户端不能替代修复远端连通。

### 5. 更新源码后重新构建

```bash
# 自动控制栈
cd /home/zcrcomputer/Projects/lite_hackthon_repo
CMAKE_BUILD_PARALLEL_LEVEL=2 bash tools/build.sh --executor sequential
bash tools/check_build.sh

# VR 栈：另开终端
cd /home/zcrcomputer/Projects/PrimeLite-VR-TeleopStudio
bash build_vr.sh
```

PICO SDK 源码改变后，在 VR 仓库根目录重新安装：

```bash
XROBOTOOLKIT_SDK_LIB_DIR=/opt/apps/roboticsservice/SDK/x64 \
  .venv-vr/bin/python -m pip install --no-build-isolation \
  bar_teleop/bar_teleop_vr/bar_teleop_pico/vendor/xrobotoolkit_sdk
```

### 6. 结束操作

VR 会话用操作台的“停止跟随/停止全部”。自动控制真机栈使用仓库 `tools/safe_stop.sh` 的配套停止流程；不要把直接关闭终端当作已经停止电机。本轮没有启动这些会话。

## 尚待现场完成

1. PhysBrain：确认 PC 到接入卡地址的 HTTP/MCP 连接，恢复后完成鉴权和示例图定位。目前连接重置发生在成功验收之前。
2. USB-CAN：插入双适配器，绑定左右串号并核对电机 ID；不能拿其他机器的标定直接替代。
3. 相机：确认 USB 彩色、RealSense 设备、取图与深度服务。
4. 头显：确认具体型号、USB 调试授权、APK 部署、手柄输入和仿真。
5. 真机：现场标定、机械工作空间检查与低速验收，然后才联调装箱任务。

## 版本与日志

- 自动控制仓库：`0be6999330e383554560574daef8e5dd85d2cb24`。
- VR 仓库：`81c319fa30bb16095dac92625e34e30e034bc2b9`。
- 下载目录中的 `final-software-check.log`：最终软件自检。
- `pico-sdk-build.log`、`vr-check-sdk-final.log`：SDK 构建及 VR 0 失败结果。
- `physbrain-check.log`：远端调用失败类型；不含 token。
- `build-hackathon.log`、`build-vr.log`：16 包、13 包构建结果。
- `download-verification.json`：1334 个系统包的 SHA-256 校验结果。

上游入口：[机器人开发包](https://github.com/LiteCommunity-DeepCybo/lite_hackthon_repo) · [VR 操作台](https://github.com/LiteCommunity-DeepCybo/PrimeLite-VR-TeleopStudio)。
