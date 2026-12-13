"""Nonblocking face events for one packing order. No ROS or robot commands."""
import importlib.util
from pathlib import Path
import uuid

spec=importlib.util.spec_from_file_location('carbon_client',Path.home()/'Carbon-Face-800/face/face_client.py')
client=importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)

class PackingFace:
    def __init__(self,task_id=None,url='http://127.0.0.1:18765/api/packing'):
        self.client=client.FaceClient(task_id,url)
        self.stage_id=None
        self.stage=None
        self.closed=False

    def emit(self,phase,**fields):
        if self.closed:raise RuntimeError('订单显示通道已关闭')
        self.client.emit(phase,phase=phase,**fields)

    def begin(self,count):
        self.emit('start',items_total=count,items_done=0)

    def enter(self,stage,eta=None,**fields):
        self.stage_id=uuid.uuid4().hex
        self.stage=stage
        self.emit('stage_started',stage=stage,stage_id=self.stage_id,step_remaining_s=eta,**fields)
        return self.stage_id

    def passed(self,*,test_passed=False,**fields):
        if self.stage_id is None:raise ValueError('请先调用 enter，且每个阶段只能确认一次')
        self.emit('stage_completed',stage=self.stage,stage_id=self.stage_id,test_passed=test_passed,**fields)
        self.stage_id=None

    def placed(self,item,**fields):
        self.emit('place',item=dict(item),**fields)

    def heartbeat(self):
        self.emit('heartbeat')

    def complete(self,items):
        self.emit('done',items=[dict(i) for i in items])

    def close(self,wait=False):
        if not self.closed:
            self.closed=True
            self.client.close(wait=wait)
        return list(self.client.errors)
