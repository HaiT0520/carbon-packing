# 仓库维护约定

当前在 Ubuntu `/home/zcrcomputer/物理智能黑客松` 目录维护；此前 Windows 工作目录为 `E:\物理智能黑客松`。仓库名 `carbon-packing`，首版按用户确认设为私有。Ubuntu 已恢复原有提交历史，`main` 跟踪 `origin/main`，通过本机专用 SSH 部署密钥同步，密钥不入库。

本对话负责仓库维护：收到需要同步的本地项目文件后，核对内容、通过提交检查并及时提交推送；以远程分支提交核对结果确认同步成功。凭据、模型权重、视频等本地排除项继续遵守以下约定，不因上传到本机而自动入库。

1. 每完成一项有意义的工作，提交对应代码、方案变更和验证记录。用实际提交时间记录成长，不伪造历史提交。
2. 方案调整写入 `docs/idea.md`，关键取舍追加到 `records/timeline.md`。每次实验复制模板，编号后保存于 `records/runs/`，截图放在该实验的资源子目录。
3. 提交前先看 `git status` 和差异，只暂存本轮确认的文件。并行对话正在修改的文件先核对状态，避免混入未完成修改。
4. 执行 `python scripts/check_repository.py`。单文件上限采用本仓库的 45 MiB 提交规则；视频、模型权重与安装包留在外部资料区，记录文件名、大小及必要校验值。
5. 群聊、接入卡、token、本机账户配置不得提交。新增原始日志、截图、PDF 仍需内容检查，自动检查不能识别所有隐私。
6. 当前采用允许列表管理根目录，新增项目目录需要同步调整 `.gitignore`。被忽略的本地文件仍保留在原处。
7. 团队原创代码按 [MIT 许可证](../LICENSE) 发布。公开第三方资料前须单独核对授权范围。对受限资料，另建不含这些资料的发布仓库或清理所有历史中的相关文件。仅删除最新版本的文件再转公开，会让旧提交仍可访问。

当前原目录的 `.git/info/attributes` 设有 `PhysBrain/** -filter -diff -merge`，覆盖本地仍保留的上游 LFS 属性文件，保证暂存的是实际文件。克隆后的仓库不包含那两个上游属性文件，因此不需要此覆盖；若重新下载上游目录，先运行提交检查，防止只提交 LFS 指针。

首次暂存时自动生成的纯 LFS 上传钩子已备份为 `.git/hooks/pre-push.lfs-unused.bak`；正式历史没有 LFS 指针，不需要该钩子访问 LFS 锁接口。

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

当前 Windows 网络若需要系统代理，可读取其当前地址，仅对本次推送覆盖，不写入全局 Git 配置。以下适用于系统代理启用且地址为单一 `host:port` 的情况：

```powershell
$taskProxy = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings').ProxyServer
git -c "http.proxy=http://$taskProxy" -c http.sslBackend=openssl -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=45 push
```

推送遇到超时先核对远程提交，避免把本地打包完成误认为上传成功。网络不稳定时保留本地提交，换网后续传；不关闭证书校验。
