# 环境与工具

## 已有文件

| 文件 | 用途 | 当前边界 |
| --- | --- | --- |
| `连接PrimeLite.ps1` | 输入机器人地址与 token，探测 MCP 后写入本机客户端配置 | 历史草稿，不在本轮执行；尚未按完整握手和配置差异要求验收 |
| `PhysBrain/windows_probe.py` | Windows 下探活、鉴权、工具枚举与可选图片定位 | 首次入库保存已有脚本，服务验证由后续实验记录确认 |
| `PhysBrain/本地检查.py` | 对参考 Demo 做离线解析与坐标转换检查 | 不等于模型推理或机器人可执行性验证 |
| `PhysBrain/demo/` | 上游 Gradio Demo、依赖与示例图片 | 参考资料，不是本项目装箱系统 |
| `PhysBrain/model/` | 上游配置、分词器、说明与图片 | 本机当前没有权重文件 |
| `整理记录/整理.py` | 生成会前导航、提取资料和处理本地聊天 | 历史整理脚本，依赖未入库的聊天文件，不作为克隆后的启动入口 |

## 离线检查

```powershell
python PhysBrain/本地检查.py
python scripts/check_repository.py
```

第二条使用 Python 标准库与 Git。检查针对暂存区，新增文件先显式 `git add`，再检查。

## PhysBrain 服务检查

脚本依赖 Windows、Python 和 `httpx`。token 从 `PHYSBRAIN_TEAM_TOKEN` 环境变量或当前用户环境读取，不写进代码。服务地址以现场接入信息和脚本当前配置为准。

```powershell
python -m pip install httpx
python PhysBrain/windows_probe.py
```

可选图片测试会把图片发送到队伍服务，并在原图旁写入标注图：

```powershell
python PhysBrain/windows_probe.py --image PATH_TO_IMAGE --target "目标物品"
```

网络可达、鉴权成功、MCP 工具可用、模型推理成功和机器人实际动作分别验收。不要把二维像素点直接当成机械臂坐标。

## 机器人接入脚本注意事项

`连接PrimeLite.ps1` 会修改用户级环境变量与 Codex 配置。现有版本只粗检初始化响应，没有完整会话流程，也没有限定配置结构差异；保留它用于后续修订，当前不作为推荐自动配置入口。修订后应先对隔离副本验证，再备份、比对差异并确认客户端实际加载。
