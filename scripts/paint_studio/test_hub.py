from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import time
from copy import deepcopy
from hub import Hub,DEFAULTS
import bridge

class StudioTest(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.h=Hub(self.folder)
        self.seq=0
    def event(self,name,**args):
        self.seq+=1
        return self.h.action('/api/events',dict(task_id='unit',seq=self.seq,event=name,**args))
    def test_touch(self):
        self.assertTrue(self.h.action('/api/touch',{})['ok'])
        self.assertEqual(self.h.state(None)['effect']['face'],'shy')
        self.assertFalse(self.h.action('/api/touch',{})['ok'])
        self.assertIsNone(self.h.render(time.monotonic()+4)[1])
        self.h.action('/api/settings',dict(DEFAULTS,touch=False))
        self.assertFalse(self.h.action('/api/touch',{})['ok'])
        self.assertFalse(Hub(self.folder).cfg['touch'])
    def test_alias(self):
        self.h.action('/api/packing',dict(task_id='x',seq=1,phase='start'))
        self.h.action('/api/packing',dict(task_id='x',seq=2,phase='select'))
        self.assertEqual(self.h.state(None)['live']['stage'],'选箱')
        self.assertFalse(self.h.action('/api/packing',dict(task_id='x',seq=2,phase='done'))['accepted'])
    def test_priority(self):
        self.event('task_started')
        self.h.action('/api/touch',{})
        self.event('check_failed')
        self.assertFalse(self.h.action('/api/cue',dict(face='joy'))['ok'])
        self.assertTrue(self.h.state(None)['priority'])
        with self.assertRaises(ValueError):self.event('task_completed')
        self.event('adjusting')
        self.event('stage_completed',stage_id='retry',test_passed=True)
        self.event('task_completed')
        self.assertEqual(self.h.render(time.monotonic()+2)[0]['face'],'cheer')
    def test_sim_isolation(self):
        self.event('task_started')
        self.h.action('/api/sandbox',dict(task_id='test',seq=1,event='task_started'))
        self.assertEqual(self.h.state(None)['live']['task_id'],'unit')
    def test_rule(self):
        cfg=deepcopy(DEFAULTS)
        cfg['rules']['装箱']=dict(text='{stage} {done}/{total} {item}',face='shy')
        self.h.action('/api/settings',cfg)
        self.event('task_started',items_total=3)
        self.event('stage_started',stage='装箱',item={'name':'杯子'})
        self.assertEqual(self.h.state(None)['live']['speech'],'装箱 0/3 杯子')
        self.h.action('/api/settings',dict(cfg,follow=False))
        self.assertEqual(self.h.state(None)['live']['face'],'idle')
        self.h.action('/api/settings',cfg)
        self.assertEqual(self.h.state(None)['live']['face'],'shy')
    def test_readonly(self):
        with patch.object(bridge,'INBOX',self.folder/'inbox'),patch.object(bridge,'GRASP',self.folder),patch.object(bridge,'CONSOLE',self.folder):
            run=self.folder/'some'/'run.jsonl'
            run.parent.mkdir()
            run.write_text('{"event":"reach"}\n')
            tail=bridge.Tail(self.h)
            tail.read(run,'grasp')
            self.assertIsNone(self.h.activity_now)
            with run.open('a') as fh:fh.write('{"event":"observe"}\n')
            tail.read(run,'grasp')
            self.assertEqual(self.h.state(None)['effect']['key'],'observe')
            bridge.INBOX.write_text('{"phase":"start","seq":1,"task_id":"jsonl"}\n')
            tail.read(bridge.INBOX,'jsonl')
            self.assertEqual(self.h.state(None)['live']['task_id'],'jsonl')
            self.assertIsNone(self.h.state(None)['effect'])
            self.h.activity('fault','console')
            self.assertTrue(self.h.state(None)['priority'])
        self.assertIsNone(bridge.signal_for('console',{'mode':'sim','state':'双臂保持'}))
        self.assertEqual(bridge.signal_for('console',{'mode':'grip','state':'双臂保持'}),'hold')
    def test_async_adapter(self):
        import threading
        from hub import make
        from packing_face import PackingFace
        with make(0,self.folder) as srv:
            t=threading.Thread(target=srv.serve_forever,daemon=True)
            t.start()
            try:
                c=PackingFace('async-test',f'http://127.0.0.1:{srv.server_port}/api/packing')
                c.begin(1)
                c.enter('选箱')
                c.passed()
                c.enter('装箱')
                item={'id':'123','name':'软垫'}
                c.placed(item)
                c.passed()
                c.enter('稳固测试')
                c.emit('check_failed')
                c.emit('rework')
                c.enter('复测')
                c.heartbeat()
                c.passed(test_passed=True)
                c.complete([item])
                self.assertFalse(c.close(wait=True))
                self.assertEqual(srv.display.order.event,'task_completed')
                self.assertEqual(srv.display.order.items['123']['name'],'软垫')
            finally:
                srv.shutdown()
                t.join()
