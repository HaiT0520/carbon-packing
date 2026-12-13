# Carbon Face · Linux 部署

将整个 Carbon-Face-800 文件夹放到主控用户目录，保留相对路径。目标是 Ubuntu 24.04 桌面、主显示器和 800×800 机器人方屏。双击离线 HTML 可以先看效果。需要跟随装箱程序时，启动本地服务。

**给 Codex 部署**　从解压目录打开 Codex，把 [DEPLOY_PROMPT.md](DEPLOY_PROMPT.md) 里的提示词发给它。根目录的 [AGENTS.md](AGENTS.md) 是部署约定。历史美术需求在 docs/face-display 中，部署时不必重新生成。

## 从解压到上屏

1. 用文件管理器解压 ZIP，进入有本 README、setup.sh 和 face 子目录的目录，打开终端。也可用 `python3 -m zipfile -e Carbon-Face-800-Linux.zip ./unpacked` 解压，进入 `unpacked/Carbon-Face-800`。Python 解压后脚本不一定有执行位，下面均通过 sh 运行。
2. 执行 `sh setup.sh --check`。如果缺依赖，联网运行 `sh setup.sh --install`，可能需要在终端输入 sudo 密码。它只安装缺少的系统依赖并重新检查，不会启动机器人。已经通过检查就跳过安装。
3. 用普通用户在 Ubuntu 图形桌面执行 `sh start.sh`，保持此终端打开。默认打开 [工作室](http://127.0.0.1:18765/editor)。没有自动弹窗时，在本机 Chrome、Chromium 或 Edge 里手动打开链接。
4. 确认面屏已接好供电和视频线，系统“设置 → 显示器”使用扩展桌面，外屏原生 800×800，方向符合安装位置。主屏保留工作室。打开 [面屏现场检查](http://127.0.0.1:18765/display-check.html)，将窗口移到外屏，按 Ctrl+0 恢复浏览器缩放，再点“全屏检查”。确认四边绿框可见、圆形正常、中文无方框、估算像素为 800×800。若不是，检查显示器分辨率、系统缩放、浏览器缩放和全屏状态。网页本身无法改变显示器信号。
5. 点击“进入面屏”，在脸上双击全屏。也可以从工作室点“打开面屏”，把新标签单独拖到外屏并双击。面屏地址是 [/face](http://127.0.0.1:18765/face)。Esc 退出全屏。工作室设好配色后点“应用到外屏”。若遮边，调整“边缘留量”。演示期间注意桌面自动锁屏和节能设置。
6. 首次未接真实订单时，工作室右侧“联调 → 自动 → 补填与复测”。检查正常眨眼、右上角时间、底部轮播、阶段完成的折线笑眼、失败求助、复测、整单清单和回到待机。转回“真实”才会跟随上游。运行结束回启动终端按 Ctrl+C。

## 依赖和安装范围

| 用途 | 需要的环境 | 安装说明 |
| --- | --- | --- |
| 服务、接口、自检 | Python 3.10+ 标准库，回环 TCP，普通用户对解压目录有读权限 | Ubuntu 使用 python3。无需 pip、虚拟环境或编译 |
| 面屏和编辑器 | 已登录的图形桌面，现代 Chrome / Chromium / Edge，启用 JavaScript、SVG、IndexedDB、本地存储、全屏和本机回环访问 | 优先复用已有浏览器。没有时 Ubuntu 安装脚本使用 snapd 和 Chromium Snap。首次安装需网络与可用的 snapd |
| 中文文字 | 中文字体与 fontconfig | Ubuntu 包 fontconfig、fonts-noto-cjk。已有可用中文字体就复用。装字体后重新打开浏览器 |
| 显示器 | 主控系统已识别外接方屏，分辨率和方向正确 | 使用系统显示设置。可选 x11-xserver-utils 提供 xrandr，只作辅助枚举。Wayland 下以系统显示设置和实屏为准 |
| 真实装箱数据 | 同一主控上的装箱程序主动向 127.0.0.1 发送业务事件 | 见 [接口文档](face/README.md) 和 [Python 客户端](face/face_client.py)。面屏不依赖 ROS、MCP、GPU、Node、Live2D SDK 或在线模型 |

浏览器、字体、Ubuntu 系统包和硬件驱动没有打进 ZIP。已有依赖时运行无需互联网。缺包又无法联网时，可在已有浏览器和中文字体的电脑上打开 [离线试映台](output/Carbon-Face-Preview.html) 或 [离线工作室](output/Carbon-Face-Studio.html) 排练。单文件版不读取实时订单。换机前导出自己的项目 JSON，在目标工作室导入并应用。

## 自检与恢复

- `sh setup.sh --headless` 只测文件、Python、临时端口、接口和资源，不检测图形环境。也可用 `sha256sum -c SHA256SUMS` 验证原包。源码自行修改后校验失配属预期，请先确认改动。
- `sh start.sh --headless` 仅启动服务。默认只监听 127.0.0.1:18765，服务不会自启。若地址被占用，先核对是否同一服务，勿重复启动。需要换端口时使用 `sh start.sh --port 18766`，浏览器和 Python 客户端 URL 同步修改。
- 在不影响现场订单的前提下可在另一端口联调。先执行 `sh start.sh --headless --port 18766`，另开本机浏览器访问 http://127.0.0.1:18766/face，在第二个终端执行下方命令。会向隔离服务发送一笔模拟订单。不要在真实任务中直接执行 face_client.py 默认示例。
- 若只能看到待机，检查浏览器是否打开服务 URL、工作室是否处于真实模式、上游是否从 task_started 开始、任务号是否唯一、seq 是否递增。超过 30 秒的步骤应发送心跳。真实任务必须由上游确认成功。安装界面不会自动接通未知业务程序。

```sh
cd face
python3 - <<'PY'
from face_client import FaceClient
c = FaceClient(url='http://127.0.0.1:18766/api/events')
c.emit('task_started', items_total=1, items_done=0)
c.emit('stage_started', stage='选箱', stage_id='box-1', step_remaining_s=8)
c.close(wait=True)
print(c.errors or '发送完成，请看外屏')
PY
```

## 随包自检的边界

脚本会在独立端口执行测试，不接触主控真实订单。它不能判定物理显示器是否接好、观众能否读清文字或机械臂是否真的完成放置。现场请分别验收面屏显示、模拟流程和真实事件。详细使用方法见 [face/README.md](face/README.md)。
