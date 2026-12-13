from pathlib import Path
import base64,hashlib,json,shutil,re,csv,zipfile
root=Path.cwd()
p=root/'tmp/pdfs/calib'
out=root/'output/pdf'
F=Path.home()/'.calib/dsh_calib_4'
D=F.parent/'dsh_calib_3'
G=root/'records/runs/RUN-20261212-002/grasp'
E=p/'evidence'
read=lambda a:json.loads(a.read_text())
def put(name,obj):
 f=E/name
 f.parent.mkdir(parents=True,exist_ok=True)
 f.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
def cp(f,name):
 dst=E/name
 dst.parent.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(f,dst)
for ext in ['html','pdf']:cp(out/('Carbon-Packing-20261213.'+ext),'Carbon-Packing-20261213.'+ext)
for name in ['fixed-review','imu-review','screened','synthetic-only']:
 cp(F/'head-clear'/(name+'.json'),'camera/'+name+'.json')
for name in ['board','left-wide','left-ippe','left-candidates']:
 cp(D/(name+'.json'),'camera/'+name+'.json')
for im in sorted((D/'resume').glob('left_??.json')):
 raw=read(im)
 put('camera/points/'+im.name,{k:raw[k] for k in ['ids','ipts','obj','accepted','read_time','arm','fmt','execution_allowed']})
cp(root/'records/gripper-speed-20261212/result-12.5.json','demo/gripper.json')
cp(G/'near-20261212-223101-jVTc/depth-replay.json','demo/depth-replay.json')
cp(F/'queue32/validation.log','validation/tests.txt')
cp(F/'supported/gate-tests.txt','validation/gate-tests.txt')
cp(F/'ready16/timeout-replay.json','validation/timeout-replay.json')
cp(F/'supported/frames.py','validation/frames.py')
cp(F/'supported/test_gate.py','validation/test_gate.py')
for name in ['ready16','supported','queue32']:
 folder=F/name
 logs=Path((folder/'log-path').read_text())
 r=read(folder/'report.json')
 assert r['found']==read(D/'reset16/report.json')['found']
 del r['found']
 r['uid_matches_prior_inspection']=16
 put(name+'/inspection.json',r)
 for x in ['preflight.json','joint-times.csv','silent-after.json']:cp(folder/x,name+'/'+x)
 a=read(folder/'analysis.json')
 del a['audit']['source']
 a['publishers']={k:v for k,v in a['publishers'].items() if k!='changes'}
 put(name+'/analysis.json',a)
 lines=(logs/'hardware.log').read_text().splitlines()
 lines=[l for l in lines if any(v in l for v in ["Successful 'activate'","Successful 'shutdown'",'CAN write','运行期已失能','FIFO RT','SocketCanBus opened','[ERROR]'])]
 lines=['硬件日志节选，方括号内为 Unix 时间戳，单位秒。']+lines
 lines+=['','流程记录节选，时间为北京时间。']+[l for l in (folder/'run.log').read_text().splitlines() if l.startswith('2026-') or '已关闭' in l or 'JointState expired' in l and l.startswith('ValueError')]
 (E/name/'events.txt').write_text('\n'.join(lines)+'\n')
(E/'README.md').write_text("""# Carbon Packing 实机验证交付记录

Carbon Large Model 队 · 2026 年 12 月 13 日 · 北京时间

直接打开 PDF 或离线 HTML 阅读五页报告。两份文件内容相同。图像嵌在报告内。以下附件仅用于复核，包内不包含机器人启动程序、设备凭据或可部署的手眼参数。

## 演示讲稿

机器人先从桌面深度图识别黄椒，再用左腕相机检查夹指位置。虽然画面中黄椒落在两指之间，深度复核仍显示距离不足，所以机器人空载撤回。团队完成了双爪空载开合、头部固定板复核、新左腕内参拟合和 16 台电机的身份及故障检查。三次带电测试均未完成原位保持，现场完成双侧失能核验。左侧队列调至 32 后当轮未再丢帧，仍须解决反馈过期并完成手眼标定，才能验证带物装箱。

## 证据索引

- demo 保存 12 月 12 日的端点回执与黄椒位置离线复算。端点中止状态原样保留。深度拟合误差不代表绝对定位精度。
- camera 保存新左腕 8 组图像角点、板模型、原厂针孔与鱼眼候选、头部复核。右腕仅按内参对称假设处理。screened 是离线路线筛选。synthetic-only 是模拟数据，均不作为真机标定结果。
- ready16 是 11:58 轮。supported 是 12:08 轮。inspection 只含使能前读数与身份比对数量。analysis 记录时序、独立订阅和失能核验。events 是原始日志节选。silent-after 中每项依次为接口索引、累计发送包、累计接收包。两轮均在硬件激活后、Move 启动前开始停机。第二轮的关节样本均来自停机过程。
- validation 保存离线测试摘要、首轮时限回放和启动等待判断代码。启动窗口 3000 ms 用于第二、三轮的独立监测。运行和接管时保留 200 ms 新鲜度要求。禁止把 3 秒理解为可使用旧反馈的时长。
- 原始日志和高清图像留在现场。附包只提供核验子集。两轮均记录到实时调度权限告警。硬件 shutdown 后的统计线程退出错误保留在事件节选中，未归为启动失败原因。

- queue32 是 12:14 轮。对照 q-before、q-configured、q-closed、q-rollback 和 q-applied，发送队列调整后本轮没有新增丢帧。12:18 重新核实左侧 32，右侧 10。重启或重新枚举后需复核。first-fault 记录本轮停机过程中 Move 初次进入 FAULT 的状态。bridge 保存两条反馈超时记录。模拟硬件结果见 validation/mock 两份数据。

## 离线核验

在解压目录中执行 `python3 verify.py`，仅使用 Python 标准库，验证文件摘要、时序、故障读数及失能证据。另可在 validation 目录执行 `python3 test_gate.py`，复现对 1638 帧的等待逻辑测试。两项均不访问硬件，也不发起网络连接。
""")
for f in (F/'queue32').glob('q-*.json'):cp(f,'queue32/'+f.name)
for name in ['default1','udp1']:cp(F/'bench'/name/'result.json','validation/mock-'+name+'.json')
extra=(Path((F/'queue32/log-path').read_text())/'move.log').read_text().splitlines()
samples=[json.loads(row) for row in (F/'queue32/move-status.jsonl').read_text().splitlines()]
first=next(m for m in samples if m['state']=='FAULT')
put('queue32/first-fault.json',{k:first[k] for k in ['host_ns','state','detail']})
(E/'queue32/bridge.txt').write_text('\n'.join(l for l in extra if '桥状态回读' in l)+'\n')
cp(p/'verify.py','verify.py')
files=[f for f in sorted(E.rglob('*')) if f.is_file() and f.name!='SHA256SUMS' and '__pycache__' not in f.parts]
for f in files:
 if f.suffix not in ['.html','.pdf']:
    assert not re.search(r'/home/|zcrcomputer|MCP_AUTH_TOKEN|serialnumber|device_serial|/dev/v4l|/run/user|\.private/',f.read_text(),re.I),f
manifest=E/'SHA256SUMS'
manifest.write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.relative_to(E).as_posix()+'\n' for f in files))
with zipfile.ZipFile(out/'Carbon-Packing-20261213.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
 for f in files+[manifest]:z.write(f,'Carbon-Packing/'+f.relative_to(E).as_posix())
print(len(files))
