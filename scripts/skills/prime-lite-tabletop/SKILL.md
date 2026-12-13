---
name: prime-lite-tabletop
description: 适用于本机 Prime Lite 双臂桌面抓取、ChArUco 手眼和头部标定、移动工作台重定位、单腕三角化、双腕侧视、夹持提放与联调故障复盘。以原厂 lite-grasp 和 lite-camera-calibration 为基础，按本机 16 轴 MCP 执行。普通照片识别和其他机器人不使用。
---

# Prime Lite 桌面抓取

在 ~/物理智能黑客松 工作。先读 AGENTS.md 和 records/prime-lite-tabletop.md 最新条目。把观察、标定、空载接近、带物微提放回分清，按用户本轮要求选择终点。调用技能不会授权带电。

## 入口与分工

- 原厂目录为 ~/Projects/lite_hackthon_repo/lite_ws/.dsh/skills。抓取读 lite-grasp/SKILL.md 第 0 至 2 节和 scripts/grab_flow.py 对应阶段，标定读 lite-camera-calibration/SKILL.md。失败按 lite-grasp/references/INCIDENTS.md 查证。只将交付代码作为算法和判据来源。
- 项目 scripts/grasp/vendor_flow.py 接原厂 preflight、flow_gate、光流、射线、指尖修正，vendor_plan.py 复用原厂两臂顶抓与侧抓求解。两者均不发送运动。已验证的本机控制入口、碰撞检查、分核、现场规则见 [local.md](references/local.md)。需要驱动时先读该文件。
- 不在现有会话旁运行原厂 up、demo、calib_capture、verify、park 或 motion_service。原厂 up 会改用 impedance 和单指 0.040 m，demo 会额外开合，标定会主动动臂。沿用项目 regular、原厂 16 轴、MCP、固定夹爪配置和原厂停机。禁止重放 output 下的历史脚本。规划和标定数据不能更改电机零点、增益、限位或保护。

## 第一阶段，认清现场

1. 真机测试每次在启动前单独醒目提醒动作及准备时间。已有确认且条件未变时不重复问。上次有故障或现场变动时只核对变化。机身稳定、线缆及净空、人员退出、急停值守、两臂全程防坠必须落实，失能会下沉。
2. 在技能目录运行 python3 scripts/idle_check.py，核对控制进程树、锁归属、端口、CAN 注册与发送计数。调试台窗口锁和驱动会话锁分开核查。已有 8770 复用一份。项目根运行 python3 scripts/grasp/vendor_flow.py，只读核对 domain、双 CAN、标定及相机。缺少服务时按 local.md 处理。未运行的服务不能推断硬件失能。
3. 需要相机时加 --observe 全新目录，取三组画面。标准监控为 640×480。手眼缺失、相机身份改变、分辨率不符先走 [calibration.md](references/calibration.md)。允许独立静态取景和离线测算。640×480 预览不能代替原厂 1280×720 腕标定。
4. 头部 RGB-D 重测桌面与目标。运行 bash scripts/grasp/capture.sh 和 python3 scripts/grasp/pepper.py 采集目录。后者仅适合唯一、直立、完整黄椒。其他目标复用原厂冻结帧框选、点云和桌面拟合，核实唯一性。移动桌子、底座或目标后废弃旧定位。夹爪和目标同色时先圈出夹爪排除区域。
5. 进入实机抓取前通过原厂 preflight.sh ensure 和标定独立复核。先审查接口，ensure 有拉起 CAN 的副作用。确认双侧真实总线映射、1 Mbps、无竞争和 16 轴故障与姿态，不能靠禁用检查过关。全程只保留一套控制栈。

## 第二阶段，按原厂阶段执行

在已配置的试验进程中每轮新建 vendor_flow.Round(新目录)。每阶段前 require(阶段名)，收到实际证据后 record(阶段名, **证据)，字段见 phase_ok 和 test_vendor_flow.py。不能把静态估计、模拟或指令回执写成已完成动作。执行器独立验证实测状态；阶段通过也不授权运动。

1. detect → plan。先看图选物体，再按距离、双臂可达性和撤回条件选臂。离线用 source /opt/ros/jazzy/setup.bash 后运行 python3 scripts/grasp/vendor_plan.py 采集目录。默认 94 mm 只作开口上界，实测用 --opening-mm。结合本机重心、静态力矩、收肘越沿、邻物与整段回程筛选。原厂评分有提前返回，始终独立核实另一臂占位。无解先复核标定和桌位。
2. demo → tri。按当轮姿态规划到观察位，核对腕图，不顺带开合。给出目标特征像素及掩膜，原厂默认约 60 mm 水平基线、6 步。逐步验路径、稳定取帧并立即读取实测关节。camera_views 用同一臂独立标定和 FK，track 用前后向光流、多射线求交。深度复核须独立完成，区分光轴深度与到光心距离。只更新 xy，头部给顶部 z 初值。三角化失配、相机没动、角点丢失或同名点不确定均不进入 pre。另一腕可在经验证的固定位置复核，禁止假设文档中的 third_view_measure.py 已交付。
3. pre。三角化后重算手臂和抓取方式，换手时回到观察阶段。以实际腕姿、去畸变的两指尖中点和 alignment 修正横向位置，用独立深度与形状核对前后、指腹和下降通道。禁止按画面居中直接闭爪。近物减速，先在空中完成水平修正，控制回报和实际位移均要核实。
4. grasp 拆为 contact → close → lift。以原厂侧抓 4 mm 小步为参考，按实测更新，保留桌面及自碰撞检查。不能把阻抗模式阈值套到 regular。卡滞、桌面接触、位置不明不得解释成已夹到物体。确认目标进入两指包络才按授权用原厂 MCP 夹持。核对 held、开度与目标截面、反馈及图像，未确认不提。首次仅按约定微提约 15 mm，核实目标随动和开度稳定，禁止复用原厂默认大幅提升。
5. place → retreat → down。原位放回，确认有承托后松爪，核实脱离。实测重算先抬离、再同高退开、最后低位回收。正常结束按 local.md 失能。故障直接走停机和现场应急，不为补流程盲目回位。禁止依靠自动重试、反复使能或删锁恢复。失能证据不齐明确报告。

## 验证与记录

在项目根运行 bash scripts/grasp/test_vendor.sh 做离线回归。单次实测保存三路帧、时序、实际命令、停止原因、关节状态及双侧失能证据。收工重查 idle_check.py 和 audit.py。标定数据放 ~/.calib，普通实验放 output/grasp。更新 records/prime-lite-tabletop.md，单列实测、计算与尚未验证的环节。
