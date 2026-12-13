# Carbon Packing · 快递智能装箱助手

Carbon Large Model 队的物理智能黑客松项目。面向快递驿站同一订单的多物品寄送，根据物品尺寸、摆放约束和保护需求选择纸箱，联合规划物品与缓冲件的放置顺序，并通过阶段性稳固测试，按实际反馈补充缓冲或调整布局。

当前优先实现：**选箱 → 装箱规划 → 添加缓冲件 → 阶段性测试 → 调整与复测**。自动合盖、胶带封箱作为后续扩展。

仓库：[HaiT0520/carbon-packing](https://github.com/HaiT0520/carbon-packing)（默认分支 `main`）。

## 我们要解决什么

- **怎么装：** 选哪个箱子、物品放哪里、朝向如何、先放哪个，夹爪能否进入并退出。
- **怎么保护：** 为保护要求预留空间，把底垫、隔片、侧边缓冲与物品一起安排进动作序列。
- **怎么判断装好了：** 在关键阶段检查位移、倾倒和碰撞，发现松动后补填或重排，再做相同条件的测试。

项目重点是让规划、真实装箱状态和反馈调整形成闭环。预期价值是提高包装一致性、减少漏装、控制耗材；具体效果由后续对照实验记录。

## 当前进展

### 12 月 13 日上午

- [画屏工作室](docs/画屏工作室.md) 支持触摸互动、角色编辑、装箱阶段反馈和隔离事件排练。[面屏预览](records/runs/20261213-studio/panel.png) · [界面测试记录](records/runs/20261213-studio/view.txt)
- [静态验板](records/Prime-Lite-实机静态验板-20261213.md) 后完成头部复核和新左腕内参拟合。三次双臂启动测试均在完成原位保持前中止，已核验两侧失能。最后一次调整发送队列后未新增丢帧，仍出现关节反馈过期。手眼标定和带物抓取尚未完成。
- 五页实测报告可直接阅读 [PDF](records/runs/20261213-report/Carbon-Packing-20261213.pdf)，或下载 [HTML](records/runs/20261213-report/Carbon-Packing-20261213.html) 后离线打开。[演示讲稿与复核方法](records/runs/20261213-report/README.md)

![画屏工作室控制台](records/runs/20261213-studio/studio.png)

### 12 月 12 日晚

Prime Lite 在摆放多种物品的桌面上识别出黄椒，左爪接近目标，腕部画面显示黄椒进入两指之间。三维复核仍有前后和高度偏差，机器人空载撤回，尚未完成夹取、提升或装箱。

| 头部相机 · 桌面目标 | 左腕相机 · 夹爪初定位 | Carbon Face · 待机 |
| --- | --- | --- |
| ![桌面黄椒](records/runs/RUN-20261212-002/grasp/table-20261212-223416-6Oa6/rgb.jpg) | ![张开的夹爪与黄椒](records/runs/RUN-20261212-002/grasp/near-20261212-223101-jVTc/look-04-first-hand_b.jpg) | ![面屏待机画面](apps/Carbon-Face-800/local/verification/face.png) |

- [视觉定位实测与离线复算](records/runs/RUN-20261212-002/README.md) · [最后一轮侧视测试与停机复盘](records/Prime-Lite-分核实测-20261212-2333.md)
- [Carbon Face 800](apps/Carbon-Face-800/README.md) 已预设选箱、规划、装箱、检查、补填、复测与完成等阶段的表情和文案。下载[单文件预览](apps/Carbon-Face-800/output/Carbon-Face-Preview.html)后可离线打开。事件测试使用模拟订单，尚未接入真实订单。
- [16 轴调试台](apps/prime_lite_console/README.md) · [三路相机](docs/三摄像头监控.md) · [原厂夹爪交付](docs/夹爪软件交付.md)。调试台显示范围与晚间 URDF 有差异，详见[归档核对记录](records/runs/RUN-20261212-002/README.md)。

本次视觉定位使用本地 RGB-D 与腕部图像。`PhysBrain/model/` 仅含配置、分词器与说明等参考文件。

## 阅读入口

| 内容 | 入口 |
| --- | --- |
| 已确认的 idea、边界与待定规则 | [项目方案](docs/idea.md) |
| 项目成长时间线 | [开发记录](records/timeline.md) |
| 下一步工作与完成条件 | [实施路线](docs/roadmap.md) |
| 物品、纸箱、缓冲件与工位信息 | [道具清单模板](records/inventory-template.md) |
| 一次实验的计划、执行、测试与复测 | [实验记录模板](records/run-template.md) |
| 当前本机文件、入库决定与来源 | [资料归档说明](docs/assets.md) · [文件清单](docs/local-files.json) |
| 脚本入口、验证边界与用法 | [环境与工具](docs/setup.md) |
| 后续如何提交和保存实验材料 | [仓库维护约定](docs/maintenance.md) |

## 快速检查

```powershell
python PhysBrain/本地检查.py
python scripts/check_repository.py
```

第一条只检查参考 Demo 的解析和坐标转换，不加载模型。第二条检查 Git 暂存文件的大小、常见凭据、Git LFS 指针及文档本地链接。服务调用和机器人实机操作按 [环境与工具](docs/setup.md) 单独执行。

## 资料与许可

本项目由 Carbon Large Model 团队编写的原创代码采用 [MIT 许可证](LICENSE) 开源。

赛事分发的 PDF、CAD、教程截图、PhysBrain 上游文件及其他第三方代码和素材不在上述授权范围内，仍按各自的许可或使用条款处理。详见[维护约定](docs/maintenance.md)。

原始聊天、接入卡、凭据、模型权重、视频和无关工具目录留在本地。
