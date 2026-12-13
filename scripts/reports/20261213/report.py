import json,base64,hashlib,zipfile,shutil,sys
from pathlib import Path
root=Path.cwd()
p=root/'tmp/pdfs/calib'
out=root/'output/pdf'
F=Path.home()/'.calib/dsh_calib_4'
D=F.parent/'dsh_calib_3'
S=F/'supported'
G=root/'records/runs/RUN-20261212-002/grasp'
E=p/'evidence'
read=lambda a:json.loads(a.read_text())
def img(f,title):
 ext=f.suffix[1:]
 return '<figure><img src="data:image/'+ext+';base64,'+base64.b64encode(f.read_bytes()).decode()+'"><figcaption>'+title+'</figcaption></figure>'
def page(ix,code,body):
 return f'<section><header><strong>CARBON PACKING　/　PRIME LITE</strong><span>2026.12.13　·　{code}</span></header>'+body+f'<footer><span>Carbon Large Model　物理智能黑客松</span><span>实机验证记录　/　0{ix}　</span></footer></section>'
def table(s):
 rows=[]
 for i,line in enumerate(s.strip().splitlines()):
    t='th' if not i else 'td'
    rows.append('<tr>'+''.join('<'+t+'>'+x+'</'+t+'>' for x in line.split('|'))+'</tr>')
 return '<table>'+''.join(rows)+'</table>'
def box(s,w=False):
 return '<div class="aside'+(' note' if w else '')+'">'+s+'</div>'
def pair(a,b):return '<div class="pair">'+a+b+'</div>'
doc='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Carbon Packing · Prime Lite 实机验证记录</title><style>'+(p/'style.css').read_text()+'</style><body>'
doc+=page(1,'项目进展','''<div class="hero"><small>快递智能装箱助手　 /　 实机验证</small><h1>从桌面识别到抓取前定位</h1><p>团队用 Prime Lite 双臂机器人验证多物品装箱的第一步。头部相机寻找物品，腕部相机复核夹指与目标的位置，深度数据决定能否继续闭爪。</p></div>'''+pair(img(G/'table-20261212-223416-6Oa6/rgb.jpg','01　头部相机识别桌面黄椒'),img(G/'near-20261212-223101-jVTc/look-04-first-hand_b.jpg','02　左腕看见黄椒位于两指之间'))+'''
<p class="small">两张图来自 12 月 12 日的不同轮次，记录了更换左腕相机前的进展。</p>
<h2>实机测试进展</h2>'''+table("""项目|已取得的证据|验证边界
目标定位|头部 RGB-D 提取 1,216 个注册点，估计黄椒最宽约 82.7 mm。|宽度为模型估算值。
双爪开合|原厂 16 轴链路下，左右爪各完成一次空载往返。|5 段端点中止，1 段完成，详见下页。
空载接近|左爪到达高位观察点，腕部图像可见目标落在指间。|深度复核后空载撤回。
相机标定|新左腕取得 8 组静态图像，已复核头部与标定板。|手眼外参尚缺图像与关节配对。""")+box('''<b>当前交付范围</b>　实机照片、相机内参候选的验证数据、双臂通信与停机记录，以及离线复算结果。尚未验证带物闭爪、提升、放箱或完整订单。''')+'''<p class="small">后续工作将先完成固定板多姿态手眼标定，使用独立已知点检查定位，再评估带物操作。</p>''')
grip=read(root/'records/gripper-speed-20261212/result-12.5.json')
rows=['侧别与顺序|目标净开口|实测净开口|绝对误差|原厂回执']
for i,a in enumerate(grip['segments']):
 x=a['measured_gap_mm']
 y=a['target_gap_mm']
 rows.append(('左' if a['side']=='left' else '右')+f'爪　{i%3+1}|{y:.0f} mm|{x:.2f} mm|{abs(x-y):.2f} mm|'+a['phase'])
doc+=page(2,'抓取前验证','''<div class="k">12 月 12 日　/　空载实测与深度复核</div>
<h1>夹爪能张开，仍需确认物体深度</h1>
<p>两爪使用原厂 MCP 链路，单指速度设为 12.5 mm/s。每侧依次执行收拢、张开、收拢。按现场约定，以双指净开口误差约 5 mm 为空载验收范围。</p>'''+table('\n'.join(rows))+box('六段最大绝对误差为 2.12 mm。原厂报告 5 次端点中止，表中保留 aborted。此次只验证空载开合，未测量带物夹持力和重复精度。')+'''
<h2>为什么在高位撤回</h2>
<p>靠近黄椒时，两指间距实测约 92.27 mm。按估计宽度 82.73 mm 计算，居中情况下每侧约有 4.77 mm 横向余量。腕部画面可以确认水平投影，前伸距离和高度仍需独立核验。</p>
''' + table("""复核项|估计值|数据来源与含义
横向|左偏 7.6 mm|离线估计指间中心相对目标的偏差。
前伸|不足 96 mm|模型估计仍相隔约一掌宽的距离。
高度|偏高 105 mm|尚未抵达带物闭爪位置。
深度拟合误差|2.36 mm|仅衡量模型与可见点的吻合程度。""")+'''
<p class="small">第一组深度数据用于拟合，第二组同姿态数据用于复核。单一姿态的偏差不能直接用于后续运动。更换腕相机后，需要重新标定相机与腕部的相对位置。</p>''')
doc+=page(3,'相机标定','''<div class="k">12 月 13 日　/　原厂标定流程与独立复核</div><h1>头部固定板与新左腕的静态验证</h1>'''+pair(img(F/'head-clear/head_05.jpg','03　头部 D435i，清桌后固定板'),img(D/'resume/left_07.jpg','04　左腕 B，第 7 组留出图像'))+'''
<p>同一张 12 × 9 格 ChArUco 板有 54 个标记。根据实测斜邻两码中心距 42.5 mm，推算格距 30.052 mm。缺少跨多格的尺量复核。两路均按 1280 × 720 取图。</p>
<h2>头部相机　／　清桌后同一板位 12 帧</h2>'''+table("""项目|实测值|判断
棋盘内角点|88 点，RMS 0.142 px|板心估计深度减对齐深度为 −0.405 mm。
标记角点|默认窗口 3.884 px|超过 1.5 px。半径 2 px 离线复核为 0.836 px。
安装角度|模型与重力差 2.131°|未达到小于 2° 的要求，安装参数未写入。""")+'''
<h2>左腕相机　／　6 组拟合，2 组独立留出</h2>'''+table("""内角点模型|拟合 RMS|留出 7|留出 8
原厂自由焦距针孔|3.482 px|2.342 px|3.850 px
原厂固定焦距针孔|3.732 px|2.787 px|3.862 px
鱼眼候选|0.248 px|0.227 px|0.263 px""")+box('''鱼眼候选尚未部署。右腕按对称假设共享左腕内参，未独立测量。16 个候选姿态已做离线碰撞与取景检查，仍缺固定标定板条件下的实测关节和图像配对。''',True))
doc+=page(4,'控制与收工','''<div class="k">12 月 13 日　/　原位保持复测</div>
<h1>16 台电机只读正常，带电保持中止</h1>
<p>现场使用左 can2、右 can1，速率均为 1 Mbps。两轮都先逐台比对电机身份，再读取两次故障寄存器和位置。16 台身份一致，故障读数均为零，14 个臂关节均在控制模型范围内。</p>
<h2>按事件发生顺序比较两轮启动</h2>'''+table("""时间|实际事件|处理结果
11:58:41.955|驱动报告 CAN 写入失败，帧 ID 0x017FFF0E。|首轮监测未在此条警告处停机。
11:58:50.218|关节反馈超过 200 ms 未更新。最终记录到 342.252 ms 接收空档。|独立监测触发原厂停机。Move 尚未启动。
12:08:58.521|复测时相同帧 ID 再次出现 No buffer space available。|监测程序在约 46 ms 后开始原厂停机。
12:09:11 至 12:09:16|左、右两组各 8 台回报失能，硬件退出。|确认两路收发静默后关闭接口。""")+'''
<h2>调整了什么</h2>
<p>复测将 Move 启动前等待连续新帧的窗口设为 3000 ms。数据新鲜度和 Move 运行保护仍为 200 ms，底层断流策略仍为 100 ms。首轮 1638 帧离线回放排除 1 帧过期数据。第二轮在收到第一帧关节消息前便因 CAN 写入失败中止，无法据此判断保持效果。</p>'''+box('''两轮均已激活底层硬件。两轮均未进入 Move 与 MCP，未发送运动轨迹或夹爪目标。停机时的纯阻尼与正常原位保持分开记录。''')+'''
<h2>仍待验证</h2>
<p>优先核查激活初期的 CAN 发送队列与失败帧，独立检查关节广播和 DDS 传输。左腕在两轮之间出现 USB −71，已恢复预览，动态连接仍待核验。完成原位保持验证后再采集手眼数据。</p>
<p class="small">统计截止 2026 年 12 月 13 日 12:09，北京时间。附包包含两轮事件摘要、关节时序、停机证据及离线检查结果。未将两类通信异常归为同一原因。</p>''')
doc=doc.replace('模型估计仍相隔约一掌宽的距离。','前伸量不足以把物体纳入夹指深度范围。')
(out/'Carbon-Packing-20261213.html').write_text(doc+'</body></html>')
extra=page(5,'发送队列复测','''<div class="k">12 月 13 日　/　12:14 真机复测与模拟对照</div>
<h1>左侧发送队列未再丢帧，关节反馈仍有空档</h1>
<p>前两轮均出现 CAN 写入失败。本轮只将左侧 can2 发送队列长度从 10 调到 32。右侧 can1 保持 10，速率均为 1 Mbps。保留电机限位、碰撞检查和原厂超时保护。</p>'''+table("""接口|累计丢帧（前 → 后）|本轮新增|本轮发包增量
左侧 can2|13 → 13|0|29,890
右侧 can1|0 → 0|0|29,890""")+'''<p class="small">统计取自本机 tc 的队列计数。13 是先前累计值。日志未见新的 CAN 写入失败，仅证明这次复测未复现该告警。单轮结果不能证明长期稳定。</p>
<h2>从硬件就绪到中止</h2>'''+table("""时间|实际事件
12:14:39|16 台电机身份匹配，两次故障读数均为零。硬件激活后原厂检查报告关节发布频率为 100.004 Hz。
12:15:08|连续新帧通过检查，进入 Move 启动阶段。接管与运行时仍要求 200 ms 内有新反馈。
12:15:10.730|独立监测触发停机。此次关节接收空档约 336 ms。未进入 MCP，未发轨迹或夹爪目标。
12:15:12.982|停机期间，Move 从待命转入 FAULT，报告关节信息过期。桥接状态先后报告 335 和 383 ms。
12:15:22|已核实两组各 8 台失能、双侧退出、两路静默和关闭。中止后回退，12:18 在接口关闭时重新设置并确认左侧为 32。""")+'''
<h2>无动力对照</h2><p>在独立 ROS 域用原厂模拟硬件分别测试默认通信和本机 UDP 回环，两组均进入待命。接收最大间隔为 13.571 和 15.665 ms。短时模拟未复现真机故障，无法据此确定根因。</p>'''+box('''下一步需分别核查真机发布线程、DDS 传输和桥接回读。完成带电保持验证后，才能在固定板条件下采集多姿态手眼数据。''',True))
doc=(doc+extra+'</body></html>').replace('统计截止 2026 年 12 月 13 日 12:09，北京时间。','本页记录前两轮，12:14 复测见下页。')
(out/'Carbon-Packing-20261213.html').write_text(doc)
