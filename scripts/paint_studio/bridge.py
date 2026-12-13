"""Read-only adapters. Never import a motion stack or read historic actions on startup."""
import json, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
CONSOLE=Path.home()/'.local/share/prime-lite-console/logs'
INBOX=ROOT/'records'/'packing-events.jsonl'
GRASP=ROOT/'output'/'grasp'
ACTIONS={
    'observe':'observe','inspect':'observe','measure':'observe','camera-side':'observe','camera-tuck':'observe',
    'reach':'reach','hover':'reach','align':'reach','edge':'reach','withdraw':'return','home':'return',
    'reset':'return','park':'return','back':'return','retreat1':'return','stopped':'stop',
    'tuck':'moving','spread':'moving','out':'moving','unfold':'moving','mid':'moving',
}
def signal_for(source,o):
    if source=='grasp':
        return ACTIONS.get(o.get('event'))
    if source=='console' and o.get('mode')=='grip':
        s=o.get('state','')
        if o.get('reason') or s in ('会话锁定','失能未确认'):return 'fault'
        if s in ('整机收工中','驱动已报告失能'):return 'stop'
        if 'moving' in (o.get('phases') or {}).values() or '夹爪调节' in s:return 'grip'
        if '调节中' in s:return 'moving'
        if s in ('16 轴就绪','双臂保持'):return 'hold'

class Tail:
    def __init__(self,hub):
        self.hub=hub
        self.offset={}
        self.paths=[]
        self.scan()
        for p,_ in self.paths:
            try:
                st=p.stat()
                self.offset[p]=(st.st_ino,st.st_size)
            except OSError: pass
    def scan(self):
        self.paths=[(INBOX,'jsonl')]
        for root,pattern,name in [(CONSOLE,'*-grip/events.jsonl','console'),(GRASP,'*/run.jsonl','grasp')]:
            self.paths.extend((p,name) for p in root.glob(pattern) if not p.is_symlink())
    def read(self,p,source):
        if p.is_symlink() or not p.is_file():return
        st=p.stat()
        ino,n=self.offset.get(p,(0,0))
        if ino!=st.st_ino or n>st.st_size:n=0
        if n==st.st_size:return
        with p.open('rb') as f:
            f.seek(n)
            for _ in range(1024):
                line=f.readline(262145)
                if len(line)>262144:
                    self.offset[p]=(st.st_ino,st.st_size)
                    raise ValueError('过长记录')
                if not line.endswith(b'\n'):break
                self.offset[p]=(st.st_ino,f.tell())
                try:
                    obj=json.loads(line)
                    if not isinstance(obj,dict):raise ValueError('需要 JSON 对象')
                    if source=='jsonl':self.hub.event(obj,source)
                    else:
                        code=signal_for(source,obj)
                        if code:self.hub.activity(code,source)
                except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
                    self.hub.log(source,'跳过记录',str(exc)[:80])
    def run(self,stop):
        tick=0
        while not stop.wait(.25):
            tick+=1
            if tick%4==0:self.scan()
            for path,source in self.paths:
                try:self.read(path,source)
                except (OSError,ValueError) as e:self.hub.log(source,'读取异常',str(e)[:80])
