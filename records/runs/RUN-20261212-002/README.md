# RUN-20261212-002 · 桌面定位与面屏反馈

2026 年 12 月 12 日中午至 23:37，北京时间。现场在多物品桌面上识别了直立黄椒，左爪抵达高位观察点。两次深度测量未能确认闭爪位置，机器人空载撤回。独立的 Carbon Face 800 程序已能待机，并根据模拟订单切换表情。

## 黄椒和夹爪的相对位置

| 桌面观测 | 高位复核 · 头部 | 高位复核 · 左腕 |
| --- | --- | --- |
| ![初始桌面](grasp/table-20261212-223416-6Oa6/rgb.jpg) | ![头部相机中的夹爪和黄椒](grasp/near-20261212-223101-jVTc/look-04-first-head.jpg) | ![黄椒已在两指之间的投影范围内](grasp/near-20261212-223101-jVTc/look-04-first-hand_b.jpg) |

- **识别**。头部 RGB-D 提取黄色区域，以 1,216 个注册点估计椒身形状。在均匀密度假设下，估计最宽 82.73 mm。另见[桌面估计](grasp/table-20261212-223416-6Oa6/scene.json)和[黄椒拟合](grasp/near-20261212-223101-jVTc/pepper.json)。
- **初定位**。左腕画面中黄椒进入两指之间，夹爪净开口约 92.27 mm。预计每侧余量约 4.77 mm。[第一次](grasp/near-20261212-223101-jVTc/look-04-first.json)和[第二次](grasp/near-20261212-223101-jVTc/look-05-first.json)只拟合平移的误差指标分别为 12.92、12.37 mm。未在物体上闭爪或提起。
- **离线复核**。增加旋转和遮挡处理后，以第一组拟合、第二组同姿态数据核验，[拟合指标](grasp/near-20261212-223101-jVTc/depth-replay.json)为 2.36 mm。按本轮模型，指间中心仍左偏约 7.6 mm、前伸不足约 96 mm、高约 105 mm。该指标只描述模型与可见深度点的吻合程度，无法推断绝对定位精度。记录中保留了 `execution_allowed=false`。

在本目录运行 `OPENBLAS_NUM_THREADS=1 python3 -B replay.py`。归档时新增的[离线复算脚本](replay.py)读取桌面与两组近场深度、对应彩色图和关节反馈，未接入硬件。每份 `depth.raw` 为 12 帧 480 × 848 的小端 uint16 数据，内参与比例见同目录 `calib.txt`。需要 NumPy、SciPy、OpenCV 和本机原厂仓库 `~/Projects/lite_hackthon_repo` 中的网格。详见[分阶段规划](../../../docs/黄椒分阶段视觉与力矩规划.md)和[桌面操作记录](../../prime-lite-tabletop.md)。

## 主屏待机与阶段反馈

| 待机图 | 角色与事件预览 |
| --- | --- |
| ![800 × 800 待机画面](../../../apps/Carbon-Face-800/local/verification/face.png) | ![工作室](../../../apps/Carbon-Face-800/local/verification/studio.png) |

[面屏程序](../../../apps/Carbon-Face-800/face/README.md)接收订单事件。无任务时显示待机面容。选箱、规划和装箱使用阶段提示及倒计时，检查失败时从惊讶转为担心，补填和复测后根据回执更新。整单完成事件触发庆祝和清单展示。[隔离验证](../../../apps/Carbon-Face-800/local/verification/events.txt)覆盖了显示与退回待机，尚未用真实订单验收。

下载[离线流程预览](../../../apps/Carbon-Face-800/output/Carbon-Face-Preview.html)或[单文件编辑器](../../../apps/Carbon-Face-800/output/Carbon-Face-Studio.html)即可本地查看。原包保留 38 项校验值。面屏的 `local/control.sh` 取自 12 日版备份 `control.original.sh`，保留[本机说明](../../../apps/Carbon-Face-800/local/本机使用.md)，验证日志按文本保存。13 日的画屏工作室改动不在本次归档中。

## 其他实测与未解决事项

| 记录 | 结果 |
| --- | --- |
| [右臂招手](prime-lite/wave/右臂招手实测.md)与[双臂迎宾](prime-lite/welcome/双臂迎宾实测.md) | 右臂完成招手。双臂提速迎宾因夹爪中止，保留回撤数据。旧夹爪控制代码已退役。 |
| [夹爪重构](../../gripper-rebuild/README.md)与[12.5 mm/s 实测](../../gripper-speed-20261212/result-12.5.json) | 原厂链路按单指 12.5 mm/s 固定。双爪空载往返符合现场约 5 mm 的净开口验收范围，保留原厂端点中止状态。 |
| [23:33 侧视测试](../../Prime-Lite-分核实测-20261212-2333.md) | 右臂完成 8 段。左腕相机掉线、取图 503 后停机，右臂失能过渡存在异常帧。见[时序](grasp/affinity-20261212-232943-y0aM/analysis.json)与[停机反馈](grasp/affinity-20261212-232943-y0aM/shutdown-right.json)。 |

归档时离线检查通过桌面与规划 63 项、相机 4 项、面屏 10 项。[调试台](../../../apps/prime_lite_console/README.md) 112 项通过，`test_elbow_limits_sync` 失败。调试台模型的左肘上限和右肘下限为 +2.5°、−2.5°，晚间 URDF 对应值为 +20°、−20°。本次原样记录差异，没有修改限位或重新启动真机。调试台快照未打包第三方 wheel，校验清单仅列随附文件，离线测试需环境提供 pytest。

在本目录执行 `sha256sum -c SHA256SUMS` 核对选入的 124 份数据和图像。源目录为本机 `output/`，保留相对层级。部分文本统一换行、缩短本机路径或替换发布者标识。现场日志、视频、含可辨认人员的照片及凭据留在本地。
