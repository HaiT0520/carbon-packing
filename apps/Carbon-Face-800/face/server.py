"""Local display service. No ROS, motor or camera dependencies."""
import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).parent
MEDIA = {'.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.png': 'image/png'}
FILES = {'/'+p.name: p for p in ROOT.iterdir() if p.suffix in MEDIA}
FILES.update({'/': ROOT/'editor.html', '/editor': ROOT/'editor.html', '/face': ROOT/'index.html'})
EVENTS = set('task_started stage_started step_started progress item_placed item_removed stage_completed check_failed adjusting help paused resumed failed cancelled task_completed heartbeat'.split())
ALERTS = {'help', 'paused', 'failed', 'cancelled', 'check_failed'}
ENDS = {'failed', 'cancelled', 'task_completed'}


def label(item):
    dims = item.get('size_mm')
    parts = [item.get('name') or '未命名物品', item.get('category')]
    if dims:
        parts.append('×'.join(map(str, dims))+' mm')
    return ' · '.join(filter(None, parts))


def valid_item(item):
    if not isinstance(item, dict):
        return False
    if any(not isinstance(item.get(k, ''), str) for k in ('id', 'name', 'category')):
        return False
    size = item.get('size_mm')
    return size is None or (isinstance(size, list) and len(size) == 3 and
                            all(type(x) in (int, float) and 0 < x < 1e7 for x in size))


class Order:
    def __init__(self):
        self.task = None
        self.seen = set()
        self.seq = -1
        self.event = 'idle'
        self.items = {}
        self.stages = set()
        self.meta = {}
        self.joy_end = self.updated = self.last = 0
        self.joy = ''
        self.feedback = None
        self.eta = None
        self.unstable = False

    def accept(self, msg, now):
        event, task, seq = [msg.get(k) for k in ('event', 'task_id', 'seq')]
        if not isinstance(event, str) or event not in EVENTS or not isinstance(task, str) or not task or type(seq) is not int or seq < 0:
            raise ValueError('event / task_id / seq')
        for key in ('stage', 'stage_id', 'step_id', 'action', 'speech', 'hint'):
            if not isinstance(msg.get(key, ''), str):
                raise ValueError(key)
        for key in ('items_done', 'items_total', 'stages_done', 'stages_total', 'step_remaining_s'):
            if key in msg and msg[key] is not None and not (type(msg[key]) in (int, float) and 0 <= msg[key] < 1e9):
                raise ValueError(key)
        if 'item' in msg and not valid_item(msg['item']):
            raise ValueError('item')
        if 'items' in msg and (not isinstance(msg['items'], list) or not all(valid_item(it) for it in msg['items'])):
            raise ValueError('items')
        if event in ('item_placed', 'item_removed') and not msg.get('item', {}).get('id'):
            raise ValueError('item.id')
        if event == 'stage_completed' and not msg.get('stage_id'):
            raise ValueError('stage_id')
        if event == 'task_started':
            if task in self.seen:
                return False
            previous = self.seen
            self.__init__()
            self.seen = previous | {task}
            self.task = task
        if self.task != task or seq <= self.seq or self.event in ENDS:
            return False
        if self.event in ('help','paused') and event in ('task_completed','stage_completed'):
            raise ValueError('请先恢复任务')
        if event == 'task_completed' and self.unstable and not msg.get('test_passed') is True:
            raise ValueError('复测尚未确认通过')
        if event == 'progress' and self.event in ('stage_completed','check_failed'):
            return False
        if self.event in ('paused','help') and event not in ('resumed','heartbeat','help','paused','failed','cancelled'):
            return False
        if event == 'stage_completed' and msg['stage_id'] in self.stages:
            return False
        if self.unstable and event == 'stage_completed' and msg.get('test_passed') is not True:
            raise ValueError('复测尚未确认通过')
        self.seq, self.last = seq, now
        if event == 'heartbeat':
            return True
        if event in ('stage_started', 'step_started', 'adjusting','stage_completed') or event in ALERTS:
            for k in ('item', 'action', 'speech', 'hint'):
                self.meta.pop(k, None)
            self.eta = None
        if event in ('item_placed','item_removed','resumed'):
            self.eta=None
            for k in ('speech','hint','action'):
                self.meta.pop(k,None)
        if event == 'resumed':
            self.meta.pop('item', None)
        self.meta.update({k:v for k,v in msg.items() if k in (
            'stage', 'stage_id', 'item', 'action', 'speech', 'hint', 'items_total',
            'stages_done', 'stages_total','items_done')})
        if 'step_remaining_s' in msg:
            secs = msg['step_remaining_s']
            self.eta = now + secs if secs is not None else None
        if 'items' in msg:
            self.items = {it.get('id') or f'row-{i}': it for i,it in enumerate(msg['items'])}
        if event in ('item_placed', 'item_removed'):
            it = msg['item']
            if event == 'item_placed':
                self.items[it['id']] = it
            else:
                self.items.pop(it['id'], None)
            self.meta['items_done'] = msg.get('items_done',len(self.items))
            if not self.meta.get('speech'):
                self.meta['speech']='放好一件啦～' if event=='item_placed' else '让我重新摆一下～'
        if event in ALERTS:
            self.joy_end = 0
        if event == 'check_failed':
            self.unstable = True
        if msg.get('test_passed') is True and event in ('stage_completed','task_completed'):
            self.unstable = False
        if event == 'stage_completed':
            self.stages.add(msg['stage_id'])
            if not self.unstable:
                self.joy_end = now + 1.25
                stage = self.meta.get('stage')
                self.joy = msg.get('speech') or {'装箱':'物品都放好啦！','选箱':'选好箱子啦！','复测':'稳稳的！'}.get(stage,(stage or '这一步')+'完成啦！')
        if event != 'progress':
            self.updated=now
        self.event=event
        if event=='stage_completed':
            self.feedback=None
            self.feedback=self.state(now)
        return True

    def state(self, now):
        m, e = self.meta, self.event
        age = now-self.updated
        stage = m.get('stage','')
        details = []
        for key, name in (('items','件'),('stages','阶段')):
            total = m.get(key+'_total')
            done = m.get(key+'_done')
            if done is None and key=='items' and self.items:
                done=len(self.items)
            if total and done is not None:
                details.append(('已装 ' if key=='items' else '已完成 ')+f'{done}/{total} {name}')
        if stage:
            if details:
                details[0]=stage+' · '+details[0]
            else:
                details.append(stage)
        if m.get('action'):
            details.insert(0, m['action'])
        if m.get('item'):
            details.append(label(m['item']))
        def result(face='idle', speech='', rows=None, eta=None, elapsed=age):
            return dict(task_id=self.task, seq=self.seq, event=e, stage=stage, face=face,
                        speech=speech, rows=(details if rows is None else rows) or [''],
                        eta=eta, elapsed=max(0,elapsed))
        if e=='idle':
            return result()
        if e not in ENDS and now-self.last > 30:
            return result('worry','等一下，正在同步…',['暂未收到任务状态'])
        if now < self.joy_end:
            if self.feedback:
                return dict(self.feedback,elapsed=max(0,now-self.joy_end+1.25))
            return result('joy',self.joy)
        if e=='task_completed':
            elapsed=now-max(self.updated, self.joy_end)
            if elapsed < 2.5:
                return result('cheer','装箱完成啦！',[f'本单共 {len(self.items)} 件' if self.items else '全部完成'],elapsed=elapsed)
            return result('summary','都装好啦～',[label(it) for it in self.items.values()] or ['全部完成'],elapsed=elapsed-2.5)
        if e in ALERTS:
            msg={'help':'可以帮帮我吗？','paused':'我先等一等','failed':'这次没装好…',
                 'cancelled':'任务已取消','check_failed':'咦，有点松！'}[e]
            face='surprise' if e=='check_failed' and age<.9 else 'worry'
            return result(face,m.get('speech') or msg,[m.get('hint') or m.get('action') or stage or msg])
        line={'选箱':'让我挑个箱子～','装箱规划':'怎么放最合适呢？','规划':'怎么放最合适呢？',
              '稳固测试':'检查一下稳不稳～','复测':'再检查一次吧','装箱':'我会轻轻放好～'}.get(stage,'让我想想…')
        if e=='stage_completed':
            return result('think','等下一步哦～',details)
        if e=='adjusting':
            line='再垫稳一点～'
        return result('think',m.get('speech') or line,details,max(0,self.eta-now) if self.eta else None)


class Display:
    def __init__(self):
        self.order = Order()
        self.lock = threading.Lock()
        self.control = {'mode':'live'}
        self.project = None
        self.rev = time.time_ns() // 1000000


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, status, data, kind='application/json'):
        if not isinstance(data, bytes):
            data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url=urlsplit(self.path)
        if url.path in FILES:
            p=FILES[url.path]
            return self.send_data(200,p.read_bytes(),MEDIA[p.suffix])
        if url.path!='/api/state':
            return self.send_error(404)
        d=self.server.display
        with d.lock:
            now=time.monotonic()
            data=dict(live=d.order.state(now),control=d.control,revision=d.rev,
                      age=now-d.control.get('start',now))
            if str(d.rev)!=parse_qs(url.query).get('rev',[''])[0]:
                data['project']=d.project
        self.send_data(200,data)

    def do_POST(self):
        host=self.headers.get('Host','')
        if host not in ('127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)):
            return self.send_error(403)
        if self.headers.get('Origin','http://'+host)!='http://'+host:
            return self.send_error(403)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':
            return self.send_error(415)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 20*1024*1024:
                raise ValueError('请求大小超过限制')
            obj=json.loads(self.rfile.read(size))
            if not isinstance(obj,dict):
                raise ValueError('需要 JSON 对象')
            d=self.server.display
            with d.lock:
                if self.path=='/api/events':
                    res={'accepted':d.order.accept(obj,time.monotonic())}
                elif self.path=='/api/control':
                    if obj.get('mode') not in ('live','manual','demo'):
                        raise ValueError('mode')
                    d.control={**obj,'start':time.monotonic()}
                    res={'ok':True}
                elif self.path=='/api/project':
                    if not isinstance(obj.get('layers'),list):
                        raise ValueError('layers')
                    d.project=obj
                    d.rev+=1
                    res={'revision':d.rev}
                else:
                    return self.send_error(404)
            self.send_data(200,res)
        except (ValueError,TypeError,KeyError) as exc:
            self.send_data(400,{'error':str(exc)})


def make_server(port=18765):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.display=Display()
    return server


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--open',action='store_true')
    parser.add_argument('--port',type=int,default=18765)
    args=parser.parse_args()
    with make_server(args.port) as http:
        print(f'http://127.0.0.1:{args.port}/editor   http://127.0.0.1:{args.port}/face',flush=True)
        if args.open:
            import webbrowser
            # Some Linux browser launchers wait for the window to close.
            threading.Thread(target=webbrowser.open,
                             args=(f'http://127.0.0.1:{args.port}/editor',),
                             daemon=True).start()
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
