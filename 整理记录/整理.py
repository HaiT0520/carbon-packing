from pathlib import Path
import json,html,zipfile,hashlib,datetime,pymupdf
p=Path('E:/物理智能黑客松'); src=p/'赛前分发文件'; out=p/'整理记录'
j=json.loads((out/'群聊原始记录.json').read_text(encoding='utf-8'))
lines=['比赛群当前可访问聊天记录（北京时间）','范围：2026-11-18 至 2026-12-09；73条。更早分页为空；入群时间未确认；type 8系统元素未解码，图片未转录。','']
for m in j['messages']:
 t=datetime.datetime.fromtimestamp(int(m['msgTime']),datetime.timezone(datetime.timedelta(hours=8)))
 lines.append(f"{t:%Y-%m-%d %H:%M:%S} | QQ {m['senderUin']} | 消息 {m['msgId']}")
 lines.extend(e.get('text') or ('[附件] '+e['media']['fileName'] if e.get('media') else '[未转录元素 type='+str(e['type'])+']') for e in m['elements'])
(out/'群聊可读记录.txt').write_text('\n'.join(lines),encoding='utf-8')
groups={k:[] for k in ['01 赛事规则','02 软件与系统','03 硬件组装','04 接线与电机标号','05 CAD图纸']}
files=list(src.rglob('*')); manifest=[]
for f in files:
 if not f.is_file(): continue
 n=f.name
 cat='01 赛事规则' if '参赛' in n else '02 软件与系统' if '操作教程' in n else '05 CAD图纸' if f.suffix.lower() in ['.step','.stp'] else '03 硬件组装' if '拼装' in n or '安装手册' in n else '04 接线与电机标号'
 groups[cat].append(f)
 manifest.append({'category':cat,'path':str(f),'bytes':f.stat().st_size})
 if f.suffix=='.pdf':
  d=pymupdf.open(f); (out/(f.stem+'.txt')).write_text('\n'.join(f'第{i+1}页\n'+page.get_text() for i,page in enumerate(d)),encoding='utf-8')
z=zipfile.ZipFile(next(src.glob('*.zip')))
assert z.testzip() is None
dest=p/'工具解压'
for name in z.namelist():
 assert (dest/name).resolve().is_relative_to(dest.resolve())
z.extractall(dest)
(out/'文件清单.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
body='''<h1>物理智能黑客松 · 会前资料导航</h1><p>整理日期：2026-12-09。原始文件保留在“赛前分发文件”，按下列入口阅读。</p>
<h2>今天先做什么</h2><p><b>15:40 到少院308签到；16:00–17:40培训。</b>最新群通知比手册的17:30结束晚10分钟，以群通知安排为准。尽量全员签到，确有困难至少保证队内有人到场；老师已同意有课同学晚些签到。</p>
<ol><li>先看参赛手册第2、5–8页：赛程、提交要求、评审。</li><li>确认队内至少两人已填环境问卷（群通知截止12月8日中午12点，当前完成状态未知）。</li><li>确认可用的Ubuntu电脑。手册要求Ubuntu 24.04、ROS2 Jazzy；操作教程主要覆盖双系统、示教和PICO，未提供完整ROS2安装章节。</li><li>带笔记本、充电器、数据线及转接设备。现场确认仓库与软件包交付方式。</li></ol>
<h2>资料缺口与会前提问</h2><ul><li>GitHub：12月9日09:43群回复“今天或周五给”，当前读取记录未见仓库地址。需要Prime-Lite-main示教包和Lite-teleop-pico4ultra-v2遥操包及配套APK。</li><li>操作教程引用的双系统上下集、Record-Replay、PICO4Ultra教学视频，当前资料目录未见对应文件。已下载网盘目录只有拼装与电机标号两段视频。</li><li>ROS2 Jazzy、harness知识库、PhysBrain本地模型和DeepSeek API资源的发放、依赖版本和部署要求，现场确认。</li><li>定制改造：手册第2页写最晚12月9日上午，第7页写12月9日，且要求赛制说明后提交。若计划改造，今天优先确认是否还能申报；需图纸、尺寸、材料、安装位置、受力与接线变更说明，导师确认后实施。</li><li>普通虚拟机最初被否定，后续解释为串口/CAN连接与稳定性难以保障；WSL2可尝试但配置麻烦。赛事建议原生Ubuntu双系统。</li></ul>
<h2>比赛与交付</h2><p>12月11–13日，东区物质楼BC连廊三楼报告厅。11日13:00签到，下午组装、调试，晚上讨论与验收；12日自主开发；13日上午优化与预审，14:15路演，每队8分钟展示+4分钟问答。</p><p><b>12月13日11:30前</b>将公开代码仓库链接（含许可）、项目说明PPT/PDF、带关键截图的时间线开发记录提交至 tenglj@ustc.edu.cn；命名“队伍名-材料类型-版本”。定制图纸联系 chennaxi@deepcybo.com。</p><p>开放命题，核心是自主定义任务并完成真机Demo。手册列你的队伍为Carbon Large Model，6人，队长林绍棠。评审关注场景、创新、技术、真机完成度、工程记录和表达协作。</p>
<h2>资料阅读顺序</h2>'''
for cat,fs in groups.items():
 body+=f'<h3>{cat}</h3><ul>'
 for f in fs: body+=f'<li><a href="{f.as_uri()}">{html.escape(f.name)}</a> · {f.stat().st_size/1024/1024:.1f} MB</li>'
 body+='</ul>'
body+='''<p>压缩包已通过ZIP完整性检查，内容为Windows电机工具motor_toolV13，已解压至“工具解压”；未运行安装程序。数字名MP4按群发布上下文归入电机标号，未逐帧核验。视频文件存在不等于已验证完整播放。</p><h2>硬件操作要点</h2><p>先断电再接线，检查极性与短路后上电；改ID时单颗电机只接一个接口。左臂11–18、右臂21–28。断电时手臂会自然下垂，需支撑。接线与标定以培训和原始图示为准。</p><h2>来源与覆盖范围</h2><p>当前读取73条记录，时间范围11月18日至12月9日09:53；继续向前分页返回0条。无法据此确认入群日期或完整云端历史。图片及系统元素未完整转录。群消息中的9个不同文件均在本地按大小对应（参赛手册本地名带“(1)”），另有网盘2段视频；未枚举独立群文件库。</p>'''
body+=f'<p><a href="{(out/"群聊可读记录.txt").as_uri()}">聊天记录</a> · <a href="{(out/"文件清单.json").as_uri()}">文件清单</a> · <a href="{(dest/"motor_toolV13").as_uri()}">已解压电机工具</a></p>'
(p/'会前资料导航.html').write_text('<!doctype html><meta charset="utf-8"><title>会前资料导航</title><style>body{max-width:1000px;margin:40px auto;padding:0 25px;font:17px/1.8 "Microsoft YaHei",sans-serif;color:#243247}h1,h2{color:#145a70}h2{border-bottom:1px solid #ddd}a{color:#075ca0}li{margin:8px 0}</style>'+body,encoding='utf-8')
print('完成：导航、聊天记录、11项文件清单、5份PDF文本、电机工具解压')
