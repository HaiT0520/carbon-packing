# 固定夹爪配置

默认净开口 5 mm，最大 94 mm，接口单指值为 0.0025 / 0.047 m。统一使用原厂 MCP 夹爪链路；不恢复旧自建操控或保护代码，不自行追加保护阈值。

`robot.urdf` 和 `calibration.yaml` 固定自已完成双爪全行程的真机配置，电机上限为 0.25 Nm / 1 A。`baseline-manifest.json` 保存基线哈希和原厂仓库提交。`profiles/verified-1mm-s.yaml` 保留原始基线；用户已确认固定 **单指 12.5 mm/s**，`motion_server.yaml` 与 `profiles/verified-12.5mm-s.yaml` 为交付默认配置。其余 `test-*` 文件只作试验记录。

## 当前双臂范围

2026-12-12 用户确认现场 staff 核实新增行程。相对 21:03 试验配置，14 个旋转关节的下限各减 10°、上限各加 10°，已调整过的端点也计入。URDF 关节及硬件接口采用一致的角度。以下为本机软件范围，非厂家通用规格。夹爪 ID 18 和 28 仍按米控制，行程、速度、标定和力矩均未修改。

| 关节 | 左臂范围 | 右臂范围 |
|---|---|---|
| 肩俯仰 | −190° 至 55° | −190° 至 55° |
| 肩侧摆 | −110° 至 120° | −120° 至 110° |
| 肩旋转 | −100° 至 100° | −100° 至 100° |
| 肘俯仰 | −145° 至 20° | −20° 至 145° |
| 腕旋转 | −100° 至 100° | −100° 至 100° |
| 腕侧摆 | −50° 至 50° | −50° 至 50° |
| 腕俯仰 | −55° 至 55° | −55° 至 55° |

本轮抓取使用调整前范围内的主动目标。保留整机碰撞检查、原厂限位、故障和通信保护。范围扩大不代表机械空间无障碍。肩俯仰跨越 −180° 时不能仅凭单圈归一化角度判断姿态。变更前后逐轴值见 release-manifest.json 中的 arm_range_update。

## 历史调整

2026-12-12 维修复位后，用户转述现场 staff 建议并确认本机行程、零位及走线。左肘 ID 14 上限从 +2.5° 调至 +10°，右肘 ID 24 下限从 −2.5° 调至 −10°。关节模型和硬件接口的配置一致。另一端限位、零点、力矩和夹爪配置不变。范围用于反馈及目标检查，测试不主动探极限。该调整不代表原厂通用规格。见 `release-manifest.json` 和 [非工作臂保持方案](../../docs/非工作臂保持方案.md)。

2026-12-12 经现场人员核实，左肩侧摆 ID 12 下限调至 −100°，右肩侧摆 ID 22 上限调至 +100°。本轮抓取目标仍限于原肩部范围。当前起姿的模型碰撞检查在左肩 −92.7°、右肩 +92.2° 附近出现上臂与机身干涉，具体位置取决于整机姿态。扩大角度范围不代表路径无碰撞，保留整机避碰与反馈检查。

启动顺序（使用同一 ROS_DOMAIN_ID=18、LOCALHOST）：

1. `bash scripts/start_gripper_hardware.sh`，启动原厂 16 轴硬件，整机使能。
2. 在已加载原厂 `tools/env.sh` 的终端运行原厂 `tools/wait_stack_ready.sh`，等待三控制器与反馈就绪。
3. `bash scripts/start_gripper_move.sh`，待原厂 `/lite_move_controller/status` 为 STANDBY 且 bridge_authorized=true。
4. `bash scripts/start_gripper_mcp.sh`。可用第一个参数选择配置文件路径；默认使用此目录的 `motion_server.yaml`。
5. 原厂 `/lite_move_controller/enable` Trigger 服务使能运动输入；加载 `.private/robot-mcp.env` 后运行 `python3 scripts/test_grippers_mcp.py --motion`。
6. 结束使用原厂 `tools/safe_stop.sh -y --disable-motors`，确认驱动两组各 8 电机失能。

脚本不带 `--motion` 时只读。开机锚定实测，不突然夹到默认位置；获授权的动作序列再通过原厂斜坡到达默认 5 mm。整机使能与现场条件仍须在各轮任务授权范围内。

## 速度含义

`profiles/test-20mm-s.yaml` 将原厂张开与闭合速度参数均设为单指 20 mm/s，其余参数与已验证配置一致。20 mm/s 来自原厂 MCP 的 `gripper_m_s=0.02` 公布参数，是本轮试验参考值，并非已证明的夹爪机械最高速度；`set_gripper` 实际斜坡由 `gripper_max_speed_m_s` / `gripper_close_speed_m_s` 控制。

URDF 的 `limit_spd=2 rad/s` 只在 CSP 生效，当前 MIT 模式会忽略，不能用它声称速度受到硬件限制。RS05 厂商空载 480 rpm（48 V）也不等于装配夹爪在现有电流/力矩上限下的可用速度。原厂加速度、接触、跟随和故障处理保持不变。

厂商规格来源：https://robstride.com/products/robStride05 。本轮按用户约 5 mm 净开口精度验收，12.5 mm/s 已完成左右各一次往返；原厂端点中止保留原始状态，由客户端先停止该段再进入下一反向段。15 / 20 mm/s 出现原厂跟随滞后中止。12.5 mm/s 是用户选定的最高实测通过档位，没有证明是夹爪机械极限。

软件接口和完整验收口径见 `docs/夹爪软件交付.md`；机器可读交接为本目录 `handoff.json`。
