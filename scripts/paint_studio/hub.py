"""Carbon Face studio, local-only HTTP service over the original order engine."""
from pathlib import Path
from collections import deque
from urllib.parse import urlsplit,parse_qs
from http.server import ThreadingHTTPServer
import argparse,json,sys,threading,time,signal
HERE=Path(__file__).resolve().parent
BASE=Path.home()/'Carbon-Face-800'
sys.path.insert(0,str(BASE/'face'))
from server import Handler,Display,Order,EVENTS,ALERTS,FILES,MEDIA
from bridge import Tail
STATE=Path.home()/'.local/share/carbon-face-800'
FACES='idle think joy worry surprise cheer wink shy summary'.split()
# key, caption, default expression, default line. Empty fields inherit Carbon Face.
RULES=[
 ('task_started','接收订单','',''),('选箱','选箱','',''),('规划','装箱规划','',''),
 ('装箱','开始装箱','',''),('step_started','执行步骤','',''),('item_placed','物品放入','',''),
 ('item_removed','取出重排','',''),('稳固测试','稳固测试','',''),('check_failed','测试未通过','',''),
 ('adjusting','补填调整','',''),('复测','复测','',''),('stage_completed','阶段完成','',''),
 ('paused','暂停','',''),('help','请求帮助','',''),('resumed','继续','',''),
 ('failed','任务失败','',''),('cancelled','任务取消','',''),('task_completed','整单成功','',''),
 ('observe','观察测量','think','我在仔细看～'),('reach','靠近目标','think','对准一下～'),
 ('moving','调整姿势','think','我在调整姿势'),('grip','夹爪调节','think','轻轻地…'),
 ('hold','双臂保持','idle',''),('return','收回手臂','idle','我回来啦～'),
 ('stop','动作停止','idle','动作已停'),('fault','调试台异常','worry','请检查调试台')]
LABEL={k:n for k,n,*_ in RULES}
ALIASES={'select':'选箱','plan':'装箱规划','pack':'装箱','check':'稳固测试','recheck':'复测'}
DEFAULTS=dict(touch=True,blink=True,gaze=True,bubble=True,follow=True,logs=True,seconds=3,
              shyText='哎呀，被发现啦～',rules={k:dict(face=f,text=t) for k,n,f,t in RULES})
def check_cfg(d):
    if not isinstance(d,dict) or set(d)!=set(DEFAULTS):raise ValueError('配置字段不完整')
    for k,v in DEFAULTS.items():
        if type(v)==bool and type(d[k])!=bool:raise ValueError(k)
    if type(d['seconds']) not in (int,float) or not 1<=d['seconds']<=8:raise ValueError('持续时间 1–8 秒')
    if not isinstance(d['shyText'],str) or len(d['shyText'])>60:raise ValueError('害羞文案过长')
    if not isinstance(d['rules'],dict) or set(d['rules'])!=set(LABEL):raise ValueError('规则不完整')
    for k,r in d['rules'].items():
        if not isinstance(r,dict) or r.get('face') not in ['',*FACES] or not isinstance(r.get('text'),str) or len(r['text'])>120:raise ValueError(k)
        if k in ALERTS|{'fault'} and r['face'] not in ('','worry','surprise'):raise ValueError('异常只能显示求助或惊讶')
        if r['face'] in ('joy','cheer','summary') and k not in ('task_completed','stage_completed'):raise ValueError('完成表情仅用于成功事件')
    return d

def save(p,obj):
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2))
    tmp.replace(p)
def read(p,fallback):
    return json.loads(p.read_text()) if p.exists() else fallback

def normalize(obj):
    obj=dict(obj)
    code=obj.pop('phase',None)
    if code is not None:
        if code in ALIASES:obj.update(event='stage_started',stage=ALIASES[code])
        else:
            names={'start':'task_started','place':'item_placed','remove':'item_removed','rework':'adjusting','done':'task_completed','error':'failed'}
            obj['event']=names.get(code,code)
    if obj.get('event') not in EVENTS:raise ValueError('未知事件')
    for k in ('items_done','items_total','stages_done','stages_total','step_remaining_s'):
        if k in obj and obj[k] is None and k!='step_remaining_s':raise ValueError(k)
    return obj

class Hub(Display):
    def __init__(self,folder):
        super().__init__()
        self.lock=threading.RLock()
        self.folder=folder
        self.cfg=check_cfg(read(folder/'settings.json',DEFAULTS))
        self.project=read(folder/'applied.json',None)
        self.history=deque(maxlen=70)
        self.overlay=None
        self.last_touch=-10
        self.panel=-10
        self.last_source=''
        self.activity_now=None
        self.touch_count=0
        self.mock=Order()
        self.touch_status='未连接'
    def log(self,src,kind,text=''):
        with self.lock:self.history.appendleft([time.strftime('%H:%M:%S'),src,str(kind)[:64],str(text)[:150]])
    def event(self,obj,src):
        with self.lock:
            data=normalize(obj)
            ok=self.order.accept(data,time.monotonic())
            if ok:
                self.last_source=src
                if data['event']!='heartbeat':
                    self.overlay=None
                    if self.cfg['follow']:self.control={'mode':'live'}
            if data['event']!='heartbeat' or not ok:
                self.log(src,data['event'],str(data.get('stage',''))+' · '+str(data.get('task_id',''))+('' if ok else ' · 已忽略'))
            return {'accepted':ok}
    def activity(self,code,source):
        with self.lock:
            if not self.cfg['logs']:return
            now=time.monotonic()
            if not self.activity_now or self.activity_now[0]!=code or self.activity_now[1]<now:
                self.log(source,code,LABEL[code])
                if code=='fault':self.overlay=None
            self.activity_now=(code,now+(8 if code=='fault' else 3),source)
    def render(self,now):
        live=self.order.state(now)
        cfg=self.cfg
        running=live['event']!='idle'
        if not cfg['follow']:
            live=Order().state(now)
        event=live['event']
        fault=live['face']=='worry' or event in ALERTS
        key=event
        if event=='stage_started':
            key={'装箱规划':'规划'}.get(live['stage'],live['stage'])
        if event=='stage_completed' and live['face']!='joy' or event=='task_completed' and live['face']!='cheer':key=None
        if live['face']=='worry' and event not in ALERTS:key=None
        if key in cfg['rules']:
            r=cfg['rules'][key]
            if r['face']:live.update(face=r['face'],mapped=True)
            if r['text']:
                meta=self.order.meta
                fields=dict(stage=live['stage'],item=(meta.get('item') or {}).get('name',''),action=meta.get('action',''),done=meta.get('items_done',len(self.order.items)),total=meta.get('items_total',''))
                line=r['text']
                for k,v in fields.items():line=line.replace('{'+k+'}',str(v))
                live.update(speech=line,mapped=True)
        signal=None
        if self.activity_now and self.activity_now[1]>now and cfg['logs'] and cfg['follow']:
            code,until,source=self.activity_now
            if code=='fault' or (not fault and (not running or event=='task_completed' and live['elapsed']>20)):
                r=cfg['rules'][code]
                signal=dict(face=r['face'] or 'idle',speech=r['text'],source=source,key=code,remaining=until-now)
                fault=code=='fault'
        if self.overlay and self.overlay['until']>now and not fault:
            signal={**self.overlay,'remaining':self.overlay['until']-now}
        return live,signal,fault
    def action(self,path,obj):
        with self.lock:
            now=time.monotonic()
            if path in ('/api/events','/api/packing'):return self.event(obj,'http' if path=='/api/events' else 'packing')
            if path=='/api/settings':
                new=check_cfg(obj)
                save(self.folder/'settings.json',new)
                self.cfg=new
                if not new['touch'] and (self.overlay or {}).get('face')=='shy':self.overlay=None
                if not new['logs']:self.activity_now=None
                self.log('studio','设置已保存')
            elif path=='/api/project':
                if obj.get('version')!=1 or not isinstance(obj.get('layers'),list) or not isinstance(obj.get('expressions'),list):raise ValueError('项目格式')
                save(self.folder/'applied.json',obj)
                self.project=obj
                self.rev+=1
                self.log('editor','已应用',obj.get('name',''))
                return dict(revision=self.rev)
            elif path=='/api/control':
                if obj.get('mode') not in ('live','manual','demo'):raise ValueError('mode')
                self.control={**obj,'start':now}
                self.overlay=None
                self.log('studio','模式',obj['mode'])
            elif path=='/api/panel':
                self.panel=now
            elif path=='/api/touch' or path=='/api/cue':
                touch=path=='/api/touch'
                if touch and not self.cfg['touch']:return dict(ok=False,reason='触摸已关闭')
                if touch and now-self.last_touch<.38:return dict(ok=False,reason='已合并连续触摸')
                face='shy' if touch else obj.get('face')
                if face=='auto':
                    self.overlay=None
                    return dict(ok=True)
                if face not in FACES:raise ValueError('表情无效')
                if self.render(now)[2]:
                    self.log('touch' if touch else 'studio','已保留异常提示')
                    return dict(ok=False,reason='当前保留异常提示')
                text=self.cfg['shyText'] if face=='shy' else ''
                text=obj.get('text',text) if not touch else text
                duration=self.cfg['seconds'] if face=='shy' else obj.get('seconds',3)
                if not isinstance(text,str) or len(text)>120 or type(duration) not in (float,int) or not 1<=duration<=30:raise ValueError('文案或时长不正确')
                source='studio'
                if touch:
                    self.last_touch=now
                    self.touch_count+=1
                    source='touch' if obj.get('device')=='touch' else 'click'
                self.overlay=dict(face=face,speech=text,until=now+duration,source=source,key=face)
                self.log(source,face,text)
            elif path=='/api/sandbox':
                data=normalize(obj)
                if data['event']=='task_started':self.mock=Order()
                accepted=self.mock.accept(data,now)
                return dict(accepted=accepted,state=self.mock.state(now))
            else:raise ValueError('未知接口')
            return dict(ok=True)
    def state(self,rev,detail=False):
        with self.lock:
            now=time.monotonic()
            live,signal,fault=self.render(now)
            res=dict(live=live,control=self.control,age=now-self.control.get('start',now),revision=self.rev,
                     effect=signal,priority=fault,settings={k:v for k,v in self.cfg.items() if k!='rules'})
            if rev!=str(self.rev):res['project']=self.project
            if detail:
                res.update(settings=self.cfg,history=list(self.history),source=self.last_source,touches=self.touch_count,
                           online=now-self.panel<4,device=self.touch_status,raw=self.order.state(now))
            return res

class StudioHandler(Handler):
    def do_GET(self):
        url=urlsplit(self.path)
        hub=self.server.display
        if url.path in ('/api/state','/api/studio'):
            rev=parse_qs(url.query).get('rev',[''])[0]
            return self.send_data(200,hub.state(rev,url.path=='/api/studio'))
        if url.path=='/api/options':
            return self.send_data(200,dict(rules=RULES,defaults=DEFAULTS,events=sorted(EVENTS)))
        if url.path=='/face':
            html=FILES['/face'].read_text().replace('</html>','<script src="/reaction.js"></script></html>')
            return self.send_data(200,html.encode(),'text/html')
        if url.path in ('/','/studio','/studio.js','/studio.css','/reaction.js','/mark.svg'):
            f=HERE/('studio.html' if url.path in ('/','/studio') else url.path[1:])
            return self.send_data(200,f.read_bytes(),MEDIA.get(f.suffix,'image/svg+xml'))
        return super().do_GET()
    def do_POST(self):
        host=self.headers.get('Host','')
        if host not in [f'{h}:{self.server.server_port}' for h in ('127.0.0.1','localhost')] or self.headers.get('Origin','http://'+host)!='http://'+host:
            return self.send_error(403)
        if self.headers.get_content_type()!='application/json':return self.send_error(415)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=20*1024*1024:raise ValueError('请求大小超限')
            obj=json.loads(self.rfile.read(n))
            if not isinstance(obj,dict):raise ValueError('需要 JSON 对象')
            json.dumps(obj,allow_nan=False)
            return self.send_data(200,self.server.display.action(self.path,obj))
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError) as e:
            return self.send_data(400,dict(error=str(e)[:180]))
        except OSError as e:
            return self.send_data(500,dict(error=str(e)[:180]))

def make(port,folder):
    srv=ThreadingHTTPServer(('127.0.0.1',port),StudioHandler)
    srv.display=Hub(folder)
    return srv

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=18765)
    ap.add_argument('--test',type=Path)
    args=ap.parse_args()
    with make(args.port,args.test or STATE) as srv:
        stop=threading.Event()
        if not args.test:
            from touch import monitor
            for task in (Tail(srv.display).run,):
                threading.Thread(target=task,args=(stop,),daemon=True).start()
            worker=threading.Thread(target=monitor,args=(srv.display,stop),daemon=True)
            worker.start()
        signal.signal(signal.SIGTERM,lambda *_: sys.exit(0))
        print('画屏工作室',srv.server_port,flush=True)
        try:srv.serve_forever()
        finally:
            stop.set()
            if not args.test:worker.join(5)
