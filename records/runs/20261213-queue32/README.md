# 2026-12-13 12:14 左 can2 发送队列修复与启动复核

**CAN 写失败未复现。关节状态仍过期，停在左腕手眼采集前。** 现场确认空载独立防坠、机身固定、人员退出和急停值守。两组各 8 台已报告失能，硬件成功退出，两路关闭。未启动 MCP，未发轨迹和夹爪目标。

## 判断依据

原厂仓库本地与远端 HEAD 均为 0be6999。[原厂 README](https://github.com/LiteCommunity-DeepCybo/lite_hackthon_repo/blob/0be6999330e383554560574daef8e5dd85d2cb24/README.md#L83-L95) 指定 1 Mbps，支持在启动参数中指定物理接口。README 提到的下级 lite_bringup/README.md 未包含在这个版本。[原厂驱动说明](https://github.com/LiteCommunity-DeepCybo/lite_hackthon_repo/blob/0be6999330e383554560574daef8e5dd85d2cb24/lite_ws/src/lite_motor_controller/lite_driver/lite_driver_plugin.xml#L29-L38) 提醒启动突发写入可能造成 ENOBUFS。现场全局写入已关闭，两只夹爪按固定配置单独写入保护值且均有成功日志，未改动。Linux 的 [send 错误说明](https://man7.org/linux/man-pages/man2/send.2.html)与 [ip link 的 txqueuelen](https://man7.org/linux/man-pages/man8/ip-link.8.html) 是本次检查依据。32 为本次对照选值，原厂未指定这一数值。

| 接口 | 队列容量变化 | qdisc 丢包累计值 | 本轮发包增量 |
|---|---|---|---|
| can2 左 | 10 → 32 | 13 → 13 | 29890 |
| can1 右 | 10 → 10 | 0 → 0 | 29890 |

[原值](q-before.json) · [修改后](q-configured.json) · [收工](q-closed.json) · [中止回退](q-rollback.json) · [12:18 重设复核](q-applied.json)。普通网口统计中 tx_dropped 为零，队列本身的累计丢帧数需单独读取。历史累计丢帧无法分配到具体启动次数。保留 can2 为 32，can1 为 10。只修改当前网络接口，重启或 USB 重新枚举后复查。

[检查工具](../../../scripts/grasp/left_can_queue.py)默认只读。以普通用户在项目根运行 `python3 scripts/grasp/left_can_queue.py`。确认失能、接口关闭且映射未变时，参数 `--apply` 设置经本轮验证的 32，`--restore` 恢复 10。只用 sudo 修改 can2 的发送队列，不开口、不发帧。工具依赖本机适配器记录，变更映射后需要重新核实身份。[离线测试](tests.txt)通过 82 + 23 项。

## 另一项故障

[16 台只读](inspection.json)均正常。硬件就绪检查约 100.004 Hz。独立订阅检测到三次空档，最长 341.184 ms。12:15:10.730 的 336.312 ms 空档触发启动监测收工。12:15:12.982 原厂 Move 由 STANDBY 转入 [FAULT](first-fault.json)，报告关节状态不新鲜。另有[桥回读超时](bridge.txt) 335 和 383 ms。未调整反馈时限。详见[时序](analysis.json)、[关节到达记录](joint-times.csv)和[原厂失能回执](events.txt)。停机后的统计线程退出错误保留在日志中。

前两次接收恢复时序号分别跳 28、29，第三次序号连续但 DDS 发送至接收时间戳差 331.961 ms。运行中仅发现一个关节广播端。真实原因仍需查关节发布线程与 DDS 通信，未证实与本轮 CAN 队列调整有关。没有以放宽保护或重复使能验证。

域 87 原厂模拟硬件仅加载 GenericSystem，不启动真机驱动、MCP 或运动输入。[默认通信](mock-default1.json)与[回环 UDP](mock-udp1.json)均进入 STANDBY，最大间隔分别 13.571、15.665 ms。两项短时对照没有复现。仅作模拟证据，未修改真机 DDS 配置。原始数据在本机 ~/.calib/dsh_calib_4/queue32 和 bench。恢复前需由 staff 处理真机反馈过期，重新验证启动和原位保持后再采集手眼。
