# Prime Lite 关节状态过期的排查与解决方案

## 结论

优先检查关节状态发布线程和 DDS 写入时的阻塞或调度延迟。真机故障发生在待命阶段，无本轮运动目标。16 台电机回报连续，独立 ROS 订阅器与 Move 同时出现反馈过期。现有数据不能证明由某个电机、多个发布者、CPU 争用或某种 DDS 配置单独引起。现场对触点的检查保留为独立排查项。

已修正启动参数服务的等待逻辑。对关节断流的根因仍需取证，未改原厂反馈保护、控制器增益、速度、驱动、ROS 域或常驻进程。

## 真机与隔离实验

| 场景 | 接收空档 | 恢复首帧年龄 | 下一帧时间戳增量 |
|---|---:|---:|---:|
| 真机待命故障 | 336.1 ms | 326.4 ms | 329.8 ms |
| 同轮收工期间 | 342.3 ms | 332.8 ms | 339.9 ms |
| 人为暂停发布工作线程 326 ms，第一次 | 336.1 ms | 326.8 ms | 330.0 ms |
| 同样暂停发布工作线程，第二次 | 336.5 ms | 326.8 ms | 329.9 ms |
| 人为暂停接收回调 336 ms，第一次 | 336.7 ms | 47.3 ms | 10.0 ms |
| 同样暂停接收回调，第二次 | 336.5 ms | 47.0 ms | 10.0 ms |

域 87 本机独立测试话题，16 个模拟值，100 Hz。用本机同版本 RealtimePublisher 的临时副本在实际发布调用前插入延时，接收端采用传感器 QoS。发布阻塞时共 64 次 try_publish 未接收新样本。延时根据实测选择，比较重点是恢复顺序。此实验可以解释现象，不能据此确定实际阻塞点。不同队列深度也会影响接收端表现。

[ROS 4.43.1 广播器源码](https://github.com/ros-controls/ros2_controllers/blob/4.43.1/joint_state_broadcaster/src/joint_state_broadcaster.cpp#L404-L416) 先写入采样时间再尝试发布。本机 /opt/ros/jazzy/include/realtime_tools/realtime_tools/realtime_publisher.hpp 的工作线程在上次发布返回后才重新接受下一条消息。[Fast DDS 2.14 发布机制](https://fast-dds.docs.eprosima.com/en/2.14.x/fastdds/ros2/ros2_configure.html) 说明同步写入可能阻塞调用线程。隔离实验反复加入、退出订阅者，默认同步与异步最大接收间隔分别为 14.253 ms 和 13.668 ms，未复现自然长停顿，暂不改全局发布模式。

[真机故障报告](Prime-Lite-维修后关节反馈故障-20261212-2310.md) · [两次断流](runs/RUN-20261212-002/grasp/diagnose-20261212-232109-eFmf/analysis.json) · [模拟对照](runs/RUN-20261212-002/grasp/diagnose-20261212-232109-eFmf/artificial/events.json) · [默认模式](runs/RUN-20261212-002/grasp/diagnose-20261212-232109-eFmf/synchronous/report.json) · [异步模式](runs/RUN-20261212-002/grasp/diagnose-20261212-232109-eFmf/async/report.json)

## 已落实的启动修正

- 仅在下次由 scripts/grasp/prepare_console.py 新生成的项目测试目录生效。参数服务发现等待由 2 秒延至 5 秒。服务上线即查询一次，响应超时仍为 2 秒。期间轮询现场取消、进程健康和 Move 故障，保留参数逐项匹配、首帧和连续反馈检查。Move 原厂 enable 的前提不变。旧目录不回放，原厂安装与调试台本体不变。
- 隔离环境 2 秒内有 4/5 次发现服务，5 秒内有 4/4 次，其中一次用时 2.593 秒。样本量有限。新生成的检查代码读取延迟提供的模拟参数成功，全程 2.742 秒。另一次含模拟 FAULT 的调用在 0.104 秒结束。[2 秒组](runs/RUN-20261212-002/grasp/diagnose-20261212-232109-eFmf/service/report.json) · [5 秒组](runs/RUN-20261212-002/grasp/diagnose-20261212-232109-eFmf/service5/report.json) · 模拟读取与故障（本机 `output/grasp/diagnose-20261212-232109-eFmf/verification.log`） · 58 项测试（本机 `output/grasp/diagnose-20261212-232109-eFmf/tests.log`）
- 本次真机的 Move FAULT 比服务发现超时早约 1.77 秒。单改服务等待时间无法解决此前的关节断流。关节反馈时限保留 200 ms，跟踪命令断流策略仍为 100 ms passive。延长前者不能让后者持续出力。禁止重盖时间戳或重发旧角度来掩盖失鲜。

## 原厂抓取工具包参考与下一轮顺序

1. 在 lite_ws/.dsh/skills/lite-grasp 中，references/INCIDENTS.md 的 INC-04 描述了计算抢占引发失鲜。references/reference.md §6.4 与 lite_grasp_agent/cpu_layout.py 按拓扑分配角色。当前[只读布局](runs/RUN-20261212-002/grasp/diagnose-20261212-232109-eFmf/cpu.json) 为 control=1、motion=2、camera=16、flow=17–20。原厂给的是逻辑核，CPU 1 与 0 共用物理核，亲和性不等同于独占。此布局仅作候选，未套用到真机。
2. 先在无动力环境做完整启动负载对照。控制与桥、运动服务、相机、视觉规划分组，按当前拓扑重算，比较默认与分组时最长发布延迟、反馈年龄和控制周期。保持单一 motion_server。不要并行启动工具包的另一套服务。该工具包采用 impedance 配置，当前机使用已交付的 regular 链路，未移植增益和夹爪参数。
3. 原厂 stack.py 按实际控制器状态等待就绪，服务发现示例用 5 秒，grasp_params.yaml 未指定延长状态新鲜度。下次获准测试时按约定单独提醒，沿用 Trace 记录发布者、源时间戳、DDS 发送与接收时间、序号和回调时间。先验证空载待命，检查最大间隔，不能仅看平均频率。出现故障按原厂流程收工。
4. 收工后用 scripts/grasp/feedback_review.py 分析该轮目录里的 joint_stalls。时间戳同机可比且发布者唯一时，按下表定位。旧记录缺 DDS 分段时间时保留空值。

| 观察 | 处置 |
|---|---|
| 同一话题同时存在多个发布端 | 按 GID 和节点归属核实实际发送者，确认失能后正常关闭重复来源 |
| 采样至 DDS 发送延迟高，序号连续但采样时间跳变 | 核对发布工作线程调度、try_publish 未接收次数和写入耗时，先比较按角色分核 |
| DDS 发送至接收延迟高 | 检查共享内存、传输队列、可靠订阅及发现事件，单独对照传输模式 |
| 接收至回调延迟高或序号跳跃 | 检查订阅执行器、回调阻塞和队列，核对另一独立接收端是否同样延迟 |
| CAN 回报也中断或故障位置位 | 按轴号和总线对照驱动及线束，交现场维护 |
