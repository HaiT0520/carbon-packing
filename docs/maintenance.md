# 仓库维护约定

当前在 `E:\物理智能黑客松` 原目录维护，不复制第二套项目。仓库名 `carbon-packing`，首版按用户确认设为私有。

1. 每完成一项有意义的工作，提交对应代码、方案变更和验证记录。用实际提交时间记录成长，不伪造历史提交。
2. 方案调整写入 `docs/idea.md`，关键取舍追加到 `records/timeline.md`。每次实验复制模板，编号后保存于 `records/runs/`，截图放在该实验的资源子目录。
3. 提交前先看 `git status` 和差异，只暂存本轮确认的文件。并行对话正在修改的文件先核对状态，避免混入未完成修改。
4. 执行 `python scripts/check_repository.py`。单文件上限采用本仓库的 45 MiB 提交规则；视频、模型权重与安装包留在外部资料区，记录文件名、大小及必要校验值。
5. 群聊、接入卡、token、本机账户配置不得提交。新增原始日志、截图、PDF 仍需内容检查，自动检查不能识别所有隐私。
6. 当前采用允许列表管理根目录，新增项目目录需要同步调整 `.gitignore`。被忽略的本地文件仍保留在原处。
7. 比赛公开版本发布前，确认项目原创代码许可，并另建去除受限资料的发布仓库或清理所有历史中的受限资料。仅删除最新版本的文件再转公开，会让旧提交仍可访问。

当前原目录的 `.git/info/attributes` 设有 `PhysBrain/** -filter -diff -merge`，覆盖本地仍保留的上游 LFS 属性文件，保证暂存的是实际文件。克隆后的仓库不包含那两个上游属性文件，因此不需要此覆盖；若重新下载上游目录，先运行提交检查，防止只提交 LFS 指针。

## 常用流程

```powershell
git status --short
git diff
git add README.md docs records
git diff --cached --stat
python scripts/check_repository.py
git commit -m "docs: 记录本轮方案和实验结果"
git push
```

示例提交命令按实际变更改写。未取得实验结果时不要使用表示已通过的提交信息。
