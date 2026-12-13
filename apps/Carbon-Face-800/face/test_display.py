import unittest
from threading import Thread
from server import Order, make_server
from face_client import FaceClient


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.o = Order()
        self.n = 0
        self.send('task_started')

    def send(self, event, **kwargs):
        self.n += 1
        return self.o.accept(dict(task_id='a', seq=self.n, event=event, **kwargs),self.n)

    def face(self, delta=0):
        return self.o.state(self.n + delta)['face']

    def test_no_false_success(self):
        self.send('step_started', step_remaining_s=1)
        self.assertEqual(self.face(3), 'think')
        cup = dict(id='cup', name='杯子', category='餐具', size_mm=[80,80,95])
        self.send('item_placed',item=cup)
        self.send('item_placed',item=cup)
        self.assertEqual(len(self.o.items),1)
        self.assertEqual(self.face(),'think')
        self.send('item_removed',item=cup)
        self.assertFalse(self.o.items)

    def test_interrupted_stage(self):
        self.send('stage_completed',stage_id='1',stage='装箱')
        self.assertEqual(self.face(),'joy')
        self.assertNotIn('装箱完成',self.o.state(self.n)['speech'])
        self.assertFalse(self.send('stage_completed',stage_id='1'))
        self.assertEqual(self.face(.5),'think')
        self.send('stage_completed',stage_id='2')
        self.send('failed')
        self.assertEqual(self.face(),'worry')
        self.assertFalse(self.send('task_completed'))

    def test_ordering(self):
        self.send('help')
        self.assertFalse(self.o.accept(dict(task_id='a',seq=1,event='task_completed'),6))
        self.assertFalse(self.send('task_started'))
        self.assertEqual(self.face(),'worry')
        self.assertTrue(self.o.accept(dict(task_id='b',seq=0,event='task_started'),7))
        self.assertFalse(self.send('task_started'))
        self.assertFalse(self.send('task_completed'))

    def test_retry_and_summary(self):
        self.send('check_failed')
        self.assertEqual(self.face(),'surprise')
        self.assertEqual(self.face(1),'worry')
        self.send('adjusting')
        with self.assertRaises(ValueError):
            self.send('task_completed')
        self.send('stage_completed',stage_id='retry',test_passed=True)
        self.send('task_completed',items=[dict(id='1',name='卡片'),dict(id='2',name='卡片')])
        self.assertEqual(self.face(),'joy')
        self.assertEqual(self.face(.5),'cheer')
        self.assertEqual(self.face(3),'summary')
        self.assertEqual(len(self.o.state(self.n+4)['rows']),2)

    def test_wait_and_reconnect(self):
        self.send('paused')
        self.assertFalse(self.send('progress'))
        self.assertEqual(self.face(),'worry')
        self.send('resumed')
        self.assertEqual(self.face(),'think')
        self.assertEqual(self.face(31),'worry')
        self.assertTrue(self.o.accept(dict(task_id='a',seq=55,event='heartbeat'),36))
        self.assertEqual(self.o.state(37)['face'],'think')

    def test_invalid_data(self):
        with self.assertRaises(ValueError):
            self.send('step_started',item={'size_mm':[3,4]})
        with self.assertRaises(ValueError):
            self.send('stage_completed')
        self.assertEqual(self.face(),'think')

    def test_fast_transition(self):
        self.send('stage_completed',stage='选箱',stage_id='A')
        self.send('stage_started',stage='装箱规划',stage_id='B')
        self.assertEqual(self.o.state(self.n)['stage'],'选箱')
        self.assertEqual(self.o.state(self.n+.3)['stage'],'装箱规划')
        self.send('stage_completed',stage_id='B')
        self.send('task_completed')
        self.assertEqual(self.face(),'joy')
        self.assertEqual(self.face(.4),'cheer')

    def test_pause_cannot_be_skipped(self):
        self.send('paused')
        self.assertFalse(self.send('step_started',stage='装箱'))
        self.assertFalse(self.send('stage_started',stage='装箱'))
        self.assertEqual(self.face(),'worry')
        self.assertTrue(self.send('resumed'))
        self.assertTrue(self.send('step_started',stage='装箱'))

    def test_preview_matches_server(self):
        from scenarios import build
        import json
        from pathlib import Path
        script=Path(__file__).with_name('traces.js').read_text(encoding='utf-8')
        self.assertEqual(build(),json.loads(script.split('const traces=',1)[1].strip().rstrip(';')))

    def test_local_endpoint(self):
        with make_server(0) as app:
            thread=Thread(target=app.serve_forever,daemon=True)
            thread.start()
            try:
                c=FaceClient(url=f'http://127.0.0.1:{app.server_port}/api/events')
                c.emit('task_started')
                c.emit('stage_started',stage='选箱')
                c.close(wait=True)
                self.assertEqual(c.errors,[])
                self.assertEqual(app.display.order.meta['stage'],'选箱')
            finally:
                app.shutdown()
                thread.join()


if __name__=='__main__':
    unittest.main()
