# 标定与相机交接

原厂 lite-camera-calibration/SKILL.md 第 0.5、3 至 8 节给出数据模型和复核步骤。所有本机标定数据放 ~/.calib，每次用新目录，旧文件保留。板模型、内参、手眼外参、头部外参分别验收，不可互相替代。

## 静态，双臂隔离动力并支撑

- 读取相机服务的 by-path、实际图幅、编码、帧号、重连次数。左手 B 和右手 A 要分别用实物遮挡变化或板的可见性确认，换 USB 口后重新识别。确认后再写 ~/.calib/cameras.json 的 wrist.left 和 wrist.right。不要按 /dev/video 序号猜测。
- 当次现场 12×9 交错 ChArUco 用 bash scripts/grasp/board_depth.sh 取头部 RGB-D。仅适用于已经核实的字典、布局及方向。检查全板平整、码号、格距、两轴尺度、角点 RMS 和深度差。board-candidate.json 是从当组深度估计的候选。用 python3 scripts/grasp/charuco_scale.py 采集目录 --reference ~/.calib/board.json 对另一组与实测图案尺寸交叉检查，不能用候选在同帧拟合成功证明绝对尺度。换板重做。手机备用图由 phone_grid.py 输出，锁缩放后传 --width-mm 写独立模型，不能混入纸板数据。
- 只读监控用 python3 scripts/grasp/vendor_flow.py --observe ~/.calib/全新目录 --board ~/.calib/board.json。不要从移动标定板的静态拍照推断手眼外参。
- 正式腕图使用原厂 1280×720。先确认既有 8770 服务归属，通知现场，再运行 bash scripts/grasp/board_wrist.sh hand_b 或 hand_a。脚本正常释放预览、单独拍摄、恢复预览并检查三路。USB2 设备先试 YUYV 10 fps，带宽确有问题才在 shell 命令末尾加 MJPG。同一组保持格式不变。结束用 camera_monitor.py start 恢复原有服务并复核。采集失败时仍要恢复，不能双开。没有关节配对的 static.json 仅供验板和内参。

## 多姿态，先规划再动臂

- 先按 local.md 做故障检查与启动提醒。固定板不动，人员离开。原厂 core.poses 的姿态仅作参考，逐臂求解本机可见且低负载的候选，检查全程、桌沿、自碰撞、另一臂和撤离。板移动后另起一组。原厂建议每臂 16 姿态，不同轴旋转充分，至少 6 个有效姿态。姿态变化后按原厂流程静置 15 秒，同时持续观察力矩与温度，不可为了拍照强撑。
- 标定窗口独占腕相机，用 board_wrist.capture 后立即配对同一时刻的实测关节，再用 observation 得到 obj、ipts，每张原图、读帧和关节时间、按原厂顺序的 q（7 轴弧度）、设备路径、异常状态一起保存。排除失步、时序不符、模糊、板动及无效读数。单臂完成先安全退回再换臂。
- 在已配置 ROS 和两套原厂 Python 包路径的离线进程中按 lite_calib_agent.solve.run 重解 views.left/right。分别看自由焦距、固定焦距、IPPE 和 5 种手眼算法的残差、板位置散布、独立留出观测。避免默认焦距占位值。外参先在副本中 dry-run，核对本机控制模型与视觉 URDF 坐标系，不覆盖固定控制配置。
- 头部 world 复核按原厂要求至少 10 组，每组收齐三路，换板时隔离动力并有支撑。另用深度和 IMU 核查头部安装。归档与索引后重跑原厂脚本 preflight.sh calib --no-gui；第 8 项需独立已知点复核，脚本的 null 不代表通过。未完成时报告实际完成的阶段。
