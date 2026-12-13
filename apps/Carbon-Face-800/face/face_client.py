"""Optional non-blocking local emitter. No robot dependencies."""
import json
import queue
import threading
import uuid
from urllib import request


class FaceClient:
    def __init__(self, task_id=None, url='http://127.0.0.1:18765/api/events'):
        self.task_id = task_id or uuid.uuid4().hex
        self.url = url
        self.errors = []
        self.seq = 0
        self.lock = threading.Lock()
        self.queue = queue.Queue()
        self.worker = threading.Thread(target=self._send, daemon=True)
        self.worker.start()

    def emit(self, event, **data):
        with self.lock:
            self.seq += 1
            self.queue.put({**data, 'event': event, 'task_id': self.task_id, 'seq': self.seq})

    def _send(self):
        agent = request.build_opener(request.ProxyHandler({}))
        while True:
            data = self.queue.get()
            try:
                if data is None:
                    return
                body = json.dumps(data, allow_nan=False).encode('utf-8')
                msg = request.Request(self.url, data=body, headers={'Content-Type': 'application/json'})
                with agent.open(msg, timeout=0.45) as res:
                    if not json.load(res)['accepted']:
                        self.errors.append((data['seq'], 'ignored'))
            except Exception as exc:
                self.errors.append((data['seq'], str(exc)))
            finally:
                self.queue.task_done()

    def close(self, wait=False):
        self.queue.put(None)
        if wait:
            self.worker.join()


if __name__ == '__main__':
    import time
    face = FaceClient()
    cup = dict(id='cup1', name='杯子', category='餐具', size_mm=[80,80,95])

    def play(delay, event, **data):
        face.emit(event, **data)
        time.sleep(delay)

    play(1, 'task_started', items_done=0, items_total=1, stages_total=4, stages_done=0)
    for i, name in enumerate(['选箱', '规划', '装箱', '稳固测试']):
        play(2, 'stage_started', stage=name, stage_id=str(i), step_remaining_s=2)
        if i == 2:
            play(7, 'step_started', item=cup, action='放入杯子', speech='让我把杯子放稳～', step_remaining_s=7)
            play(1, 'item_placed', item=cup, action='杯子已放好', step_remaining_s=None)
        if i == 3:
            play(2, 'check_failed', hint='侧边有点松')
            play(2, 'help', speech='请帮我扶一下箱子', hint='等待协助')
            play(.5, 'resumed')
            play(3, 'adjusting', action='放入泡棉', step_remaining_s=3)
            play(3, 'stage_started', stage='复测', stage_id='retry', step_remaining_s=3)
        play(1.3, 'stage_completed', stage_id='retry' if i==3 else str(i),
             stages_done=i+1, test_passed=i==3)
    face.emit('task_completed', items=[cup])
    face.close(wait=True)
    if face.errors:
        raise SystemExit(face.errors)
    print('示例事件已发送')
