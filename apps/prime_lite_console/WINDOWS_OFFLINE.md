# Windows 仅用于离线开发

在 Windows 电脑解压源码。PowerShell 进入包含 console 和 model.json 的项目目录。使用 Python 3.12 的独立环境。下方安装命令只在开发环境缺依赖时使用，需本机可访问的软件包源或换为本地 wheel 目录。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install PyQt5==5.15.10 numpy==1.26.4 PyYAML==6.0.1 pytest==8.3.5
.\.venv\Scripts\python.exe -m console
```

退出 GUI 后可执行离屏测试。测试自行创建隔离数据目录。

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\.venv\Scripts\python.exe -m pytest -q -s tests
Remove-Item Env:QT_QPA_PLATFORM
```

Windows 只用模拟和回放。无需安装 ROS、WSL 或构建 exe。ROS 模式依赖 Ubuntu 的 Bash、系统 Python 和本机工作区。Windows 开发数据默认位于用户目录下的 .local/share/prime-lite-console，可用 PRIME_HOME 指定离线目录。提交代码保留 shell 脚本 LF 换行，避免将开发机的虚拟环境、日志、姿态库或路径写入交付包。当前版本未在 Windows 实机执行。
