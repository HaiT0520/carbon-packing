# 本机资料归档

本轮从已有工作目录筛选入库，原始文件不移动。逐文件路径、大小与去向见 [本机文件清单](local-files.json)。清单中的“纳入首版”表示选中供 Git 提交，不表示文件里的功能已经运行成功。

## 纳入首版

- 项目 README、已确认方案、路线、开发时间线与记录模板。
- 现有 Prime Lite 连接草稿、PhysBrain 本地检查和 Windows 探测脚本。
- 赛事分发的 PDF、CAD 图纸，PhysBrain 通用使用说明，组装图解 PDF。
- 教程文本、截图及历史整理脚本；不包括聊天原文。
- PhysBrain 参考 Demo、示例图片、模型配置/分词器/说明与公开元数据快照。
- `会前资料导航.html` 保留 12 月 9 日历史内容和本机链接，在线阅读优先从本 README 进入；本地链接不作为 GitHub 在线导航。

## 留在本地

| 范围 | 原因 |
| --- | --- |
| 队伍接入卡 | 含队伍接入凭据 |
| 群聊原始/可读记录 | 含聊天身份、私聊或群内上下文 |
| 视频与压缩安装包 | 大文件或工具分发物，不适合常规 Git 版本记录 |
| `工具解压/` | 第三方电机工具与依赖 |
| `tmp/` | 临时下载、转换或检查产物 |
| `whale-linux-port/` | 与装箱项目无关的代理软件分析工作 |
| 缓存、模型权重、凭据、本机配置 | 可再生成、大体积或敏感数据 |
| 上游 `.gitattributes` | 避免继承上游 Git LFS 规则；本仓库显式保存选定的小文件 |
| 旧绝对路径文件清单与重复手册转录/缩略图 | 由本次相对路径清单与已收录原 PDF 替代 |

## 来源

赛事资料来自本机 `赛前分发文件/` 和 `赛时文件/`；组装图解来自现有 `output/pdf/`。相关教程与赛事资料仅作为私有队内参考，公开前应确认可再分发范围。

PhysBrain 本机下载元数据记录了以下来源与上游 revision，这些值是已有快照，不声称代表上游最新状态：

- 模型：[DeepCybo/PhysBrain1.5-8B](https://huggingface.co/DeepCybo/PhysBrain1.5-8B)，revision `a81fdfe04712084d008154cee53ed2b62775563b`。
- Demo：[DeepCybo/physbrain1-5-8b-demo](https://huggingface.co/spaces/DeepCybo/physbrain1-5-8b-demo)，revision `1b3bf31b579eb99da3967c8e75cbb3ac4cedc3fc`。
- Demo 自带说明标注示例图来自 RefSpatial-Bench 与 svla_so101_pickplace；保留其上游来源及许可说明。模型和 Demo 的本地文件未发现完整顶层许可文本，不额外授予再分发许可。

SHA-256 用于对应本轮选中文件，不能替代来源与许可核对。后续调试可能继续更新文件，以 Git 提交内容为准。
