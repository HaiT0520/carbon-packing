"""Offline tests. Never launch a real worker or a camera stream."""
import time
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PyQt5.QtCore import QProcess
from console.cameras import Feed
from console.grip_worker import Session
from console.gui import Window
from console.model import NAMES, ARMS, GRIP, show, unit
from console.motion import simulated_start
from console.single_axis import Refused
from test_grippers import Api, make

def test_panel(app, monkeypatch):
    monkeypatch.setattr(Feed, "start", lambda self:None)
    monkeypatch.setattr(QProcess, "start", lambda *args:None)
    w=Window("grip")
    w.send=Mock()
    try:
        w.show()
        app.processEvents()
        assert w.tabs.currentIndex()==4
        w.render(dict(mode="grip",generation=1,active=True,ready=False,state="启动",q={},goal={}))
        assert not w.single_go.isEnabled()
        q=simulated_start()
        for i,axis in enumerate(NAMES):
            w.last_time=time.monotonic()
            p=dict(mode="grip",generation=i+1,ready=True,active=True,q=q,goal={},state="离线测试")
            w.render(p)
            w.tabs.setCurrentIndex(4)
            w.grip_confirm.setChecked(True)
            w.tables[i//8].cellClicked.emit(i%8,0)
            assert w.tabs.currentIndex()==5 and not w.grip_confirm.isChecked()
            assert w.axis==axis==w.single_axis and w.single_name.currentIndex()==i
            v=round(show(axis,q[axis]),2)
            assert w.single_value.value()==v and w.single_value.suffix().strip()==unit(axis)
            w.single_plus.click()
            assert w.single_value.value()==v+.5 and not w.single_go.isEnabled()
            w.single_ack.click()
            assert w.single_go.isEnabled()
            w.single_plus.click()
            assert not w.single_go.isEnabled() and not w.send.called
            w.single_ack.click()
            w.single_go.click()
            w.single_go.click()
            assert w.send.call_count==1 and w.send.call_args.args==("single",)
            args=w.send.call_args.kwargs
            assert args['axis']==axis and args['value']==v+1 and args['generation']==i+1
            w.render(dict(p,busy=True,generation=i+2))
            w.select(NAMES[(i+1)%16])
            assert w.axis==axis and not w.single_go.isEnabled() and not w.single_name.isEnabled()
            w.render(dict(p,busy=False,generation=i+2))
            assert not w.single_ack.isChecked() and not w.single_go.isEnabled()
            w.send.reset_mock()
        w.single_name.activated.emit(11)
        assert w.axis == "right_elbow_pitch" and "-2.50" in w.single_bounds.text()
        w.single_value.setValue(-2.5)
        w.single_ack.click()
        assert w.single_go.isEnabled()
        w.single_value.setValue(-2.51)
        assert not w.single_ack.isEnabled() and not w.single_go.isEnabled()
        w.single_name.activated.emit(3)
        assert w.axis == "left_elbow_pitch" and "2.50" in w.single_bounds.text()
        w.single_value.setValue(2.50)
        w.single_ack.click()
        assert w.single_go.isEnabled()
        w.single_value.setValue(2.51)
        assert not w.single_ack.isEnabled() and not w.single_go.isEnabled()
        w.single_value.setValue(-5)
        w.single_ack.click()
        w.render(dict(w.s, q=q|{NAMES[3]:0.0}))
        assert not w.single_ack.isChecked() and not w.single_go.isEnabled()
        w.single_ack.click()
        w.last_time-=3
        w.single_go.click()
        assert not w.send.called
    finally:
        w.close()

class Machine(Api):
    def __init__(self, error):
        super().__init__()
        self.sent=False
        self.error_mode=error
        self.down.update(counters=dict(frames_rejected=0,limit_clamped=0,frames_published=0))
    def call(self,name,args):
        if name=="move_joints_linear":
            self.calls.append((name,args))
            self.sent=True
            if self.error_mode=="reject":
                return dict(ok=False,reason="rejected")
            if self.error_mode=="fault":
                self.down["state"]="FAULT"
            else:
                self.down["state"]="RUNNING"
            if self.error_mode=="drift":
                self.q[ARMS[-1]]+=.2
            if self.error_mode=="rejected-frame":
                self.down["counters"]["frames_rejected"]+=1
            if self.error_mode=="saturation":
                self.down["saturated_joints"]=[ARMS[0]]
            if self.error_mode=="clamp":
                self.down["counters"]["limit_clamped"]+=1
            if self.error_mode=="stale":
                self.age=1
            if self.error_mode=="cancel":
                raise InterruptedError()
            if self.error_mode!="no-follow":
                self.q.update(args["named"])
            if self.error_mode!="no-frames":
                self.down["counters"]["frames_published"]+=1
            return dict(ok=True,status=dict(armed=True,plan=dict(kind="joint_linear",dof=16,duration_s=.5)))
        result=super().call(name,args)
        if name=="get_status":
            if self.sent and self.error_mode!="no-frames":
                self.down["counters"]["frames_published"]+=1
            result["status"].update(mode="joints",plan=None,interfaces=["joint_linear"],
                limits=dict(joint_rad_s=.5,max_duration_s=30),
                counters=dict(expired=0,tick_errors=0,rejects=0,commands=int(self.sent)))
        return result

def run(error=None,**changes):
    a=Machine(error)
    s=Session(lambda p:None, lambda:None)
    s.grip=make(a)
    s.grip.sleep=time.sleep
    s.grip.observe=s.observe
    s.stack=SimpleNamespace(jobs={"fake":True})
    s.ready=True
    s.geometry=Mock()
    if error=="collision":
        s.geometry.check.side_effect=Refused("自碰撞")
    s.action(dict(op="single",generation=0,confirmed=True,axis=NAMES[0],value=-17,issued=time.monotonic())|changes)
    return s,a

@pytest.mark.parametrize("fields", [dict(axis="both"), dict(value=float("nan")), dict(issued=0),
    dict(axes=[1,2]),dict(value=180),dict(axis=GRIP[1],value=95)])
def test_bad_request(fields):
    s,a=run(**fields)
    assert not a.actions() and (s.fault or "未执行" in s.note)

@pytest.mark.parametrize("error",["cancel","fault","reject","rejected-frame","saturation","drift","clamp","stale","no-follow","no-frames",None])
def test_arm(error):
    s,a=run(error)
    assert [n for n,args in a.actions()]==["arm","move_joints_linear","stop"]
    assert list(a.actions()[1][1]["named"])==[NAMES[0]]
    assert s.ready==(error in (None,"cancel")) and not a.armed
    if error is None:
        assert "实测 -17.00" in s.note

def test_collision():
    s,a=run("collision")
    assert not a.actions() and s.ready and "自碰撞" in s.note


def test_elbow_limits_sync():
    from pathlib import Path
    import xml.etree.ElementTree as ET
    from console.gripper import profile
    from console.model import IDS, LIMITS, si
    if not (Path.home() / "物理智能黑客松/config/gripper/robot.urdf").is_file():
        pytest.skip("requires local robot profile")
    root = ET.parse(profile()[0] / "config/gripper/robot.urdf")
    n = IDS[14]
    joint = root.find(f"./joint[@name='{n}']/limit")
    driver = root.find(f"./ros2_control/joint[@name='{n}']")
    assert n == "left_elbow_pitch" and driver.findtext("param[@name='can_id']") == "14"
    assert float(joint.get("upper")) == float(driver.findtext("param[@name='upper_limit']")) == LIMITS[n][1] == si(n,2.5)
    assert LIMITS[n][0] == float(joint.get("lower")) == -2.356198
    assert float(driver.findtext("param[@name='lower_limit']")) == si(n,-135)
    n = IDS[24]
    joint = root.find(f"./joint[@name='{n}']/limit")
    driver = root.find(f"./ros2_control/joint[@name='{n}']")
    assert n == "right_elbow_pitch" and driver.findtext("param[@name='can_id']") == "24"
    assert float(joint.get("lower")) == float(driver.findtext("param[@name='lower_limit']")) == LIMITS[n][0] == si(n,-2.5)
    assert LIMITS[n][1] == float(joint.get("upper")) == 2.356199
    assert float(driver.findtext("param[@name='upper_limit']")) == si(n,135)


@pytest.mark.parametrize("direction", [1, -1])
def test_stalled_ramp(direction):
    from console.single_axis import ArmProgress
    progress = ArmProgress(0, direction)
    for i in range(15):
        progress.check(i*.05, i*.005*direction, (i*.005-.025)*direction, "ID 22")
    with pytest.raises(ValueError, match="ID 22.*单轴跟随停滞"):
        for i in range(15,31):
            progress.check(i*.05, i*.005*direction, .05*direction, "ID 22")


def test_counter_causes():
    s,_ = run("clamp")
    assert "Move 保护限幅 0→1" in s.fault and "控制权" not in s.diagnostic["title"]
    s,_ = run("rejected-frame")
    assert "Move 拒帧 0→1" in s.fault and "保护限幅" not in s.fault
