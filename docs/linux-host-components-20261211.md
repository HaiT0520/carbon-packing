# Ubuntu 机器人主控端部署依据

核对日期：2026-12-11。本轮仅查阅本机与上游文档/脚本，未安装、克隆或启动机器人服务。

## 两个主仓库

- [lite_hackthon_repo](https://github.com/LiteCommunity-DeepCybo/lite_hackthon_repo)，本轮查询 main：`0be6999330e383554560574daef8e5dd85d2cb24`。自动任务/MCP 路线：ROS 2 Jazzy、系统 Python 3.12、机器人控制/MoveIt/视觉/MCP 工作区。Move、IK、驱动等含预编译库，需随包 Pinocchio 4.0.0 兼容层。README 要求纯 ASCII 工作区路径。当前仓库公开可读，与旧 PDF 称私有仓库不同。
- [PrimeLite-VR-TeleopStudio](https://github.com/LiteCommunity-DeepCybo/PrimeLite-VR-TeleopStudio)，本轮查询 main：`81c319fa30bb16095dac92625e34e30e034bc2b9`，README 标示 v2.2.0。独立完整遥操工作区，自带 dependencies 底层包；负责网页/Tk 操作台、CAN 绑定、电机扫描、标定、头显遥操和 RViz。安装器使用 `.venv-vr`（继承系统 site-packages），不可套用旧 PDF 的统一系统 Python 说法。

两仓库可以并列保存，但不应把重复 ROS 包合并到同一 src，或同时启动两套驱动控制同一机器人。默认独立终端/工作区运行；共享控制需另行核对消息版本、标定、DDS 域与数据源仲裁。

## 必需与条件依赖

| 组件 | 范围 | 来源或安装入口 |
| --- | --- | --- |
| Ubuntu 24.04 x86_64 + Python 3.12 | 两条路线共同基线 | 本机已有 |
| ROS 2 Jazzy、ros2_control、构建链、colcon、rosdep | 主控基础 | 两仓库安装器；ROS 官方 Jazzy 文档 |
| SocketCAN、适配器驱动、双 CAN 配置、对应电机驱动/桥/标定包 | 连接真机必需 | 仓库随附底层；黑客松安装器含 iproute2、can-utils；USB-CAN 型号需接入后确认 |
| lite_move_controller、lite_moveit2、MoveIt、兼容库 | 自动任务/MCP 的默认规划路线 | lite_hackthon_repo/tools/install_deps.sh 与 build.sh |
| lite_mcp_server、mcp、uvicorn、numpy、PyYAML、Pillow、dcpolicy | MCP 自动控制路线 | lite_mcp_server/requirements.txt + 本地 lite_abstract_policy_source |
| lite_frame_service、相机接口、RealSense 驱动 | 视觉任务；深度以实际 D435i 等硬件为条件 | lite_vision_ros2；ros-jazzy-realsense2-camera |
| VR 操作台、ADB、头显应用/PC 服务 | 遥操路线 | TeleopStudio/start_vr.sh、install_vr.sh；PICO 用 XRoboToolkit PC-Service + APK，Quest 用其配套接收端/APK |
| PhysBrain 客户端 | 使用赛事远端视觉定位服务时 | 支持 Streamable HTTP 的 MCP 客户端；本机不必部署模型权重或 GPU 推理环境 |

## 已核实的安装入口

黑客松仓库根目录：

```bash
./tools/install_deps.sh --preflight
./tools/install_deps.sh --install-ros
./tools/check_deps.sh
./tools/build.sh
./tools/check_build.sh
./tools/select_domain.sh
source tools/env.sh
```

这只是上游安装流程，不代表已在本机执行或已完整验收。当前 install_deps.sh 没有 pip/MCP requirements 安装步骤，check_deps.sh 的 Python 检查只导入 yaml、pytest；MCP setup.py 的 install_requires 仅 setuptools、numpy。必须另行核验并补齐 mcp、uvicorn、Pillow、dcpolicy 等，不能只凭 check_deps 通过宣布 MCP 可用。主安装器会修改系统软件源并备份原源，实际部署时应记录变更。

TeleopStudio 根目录：

```bash
./start_vr.sh --check
./start_vr.sh
# 使用 PICO 时的独立安装入口
./install_vr.sh --with-pico
# 已有依赖后的重新构建
./build_vr.sh
```

start_vr.sh 首次普通启动会安装依赖和构建，不是只读检查。build_vr.sh 当前使用 --packages-up-to lite_bringup lite_calibration bar_teleop_pico bar_teleop_quest，因此自带 MCP、Move、视觉源码不等于这些组件已被默认构建和启动。

## 本机观察与目录建议

本机实测 Ubuntu 24.04.4 LTS、x86_64、Python 3.12.3、Git 2.43.0。/opt/ros 不存在，ros2、colcon、cmake、candump 未找到；系统 Python 未找到 mcp、uvicorn、rclpy。这不是完整依赖预检，也未检查实际 CAN/相机硬件。

后续代码工作区建议分别位于 ~/Projects/lite_hackthon_repo 和 ~/Projects/PrimeLite-VR-TeleopStudio，当前 ~/物理智能黑客松 保留 Carbon Packing 业务资料与开发记录。安装基础软件与连接真机、标定、运动验收分别进行。

## 参考

- https://github.com/LiteCommunity-DeepCybo/lite_hackthon_repo/blob/main/tools/install_deps.sh
- https://github.com/LiteCommunity-DeepCybo/lite_hackthon_repo/blob/main/lite_ws/src/lite_mcp_server/requirements.txt
- https://github.com/LiteCommunity-DeepCybo/PrimeLite-VR-TeleopStudio/blob/main/install_vr.sh
- https://github.com/LiteCommunity-DeepCybo/PrimeLite-VR-TeleopStudio/blob/main/build_vr.sh
- https://github.com/LiteCommunity-DeepCybo/PrimeLite-VR-TeleopStudio/blob/main/VALIDATION.md
- https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html
- https://moveit.ai/install-moveit2/binary/
