"""Offline startup synchronization and explicit same-window recovery."""
from types import SimpleNamespace
from unittest.mock import Mock
from PyQt5.QtCore import QProcess
import pytest
from console import gripper, grip_worker
from console.diagnostics import report
from console.gui import Window
from console.grip_worker import Session
from console.gripper import Grippers
from test_grippers import Api, PARAM, make


def delayed(states):
    api=Api()
    api.timeout=15
    call=api.call
    wait=iter(states)
    def query(name,args):
        if name=="get_status":
            api.down["state"]=next(wait,api.down["state"])
        return call(name,args)
    api.call=query
    return api


def test_enable_transition(monkeypatch):
    api=delayed(["STANDBY"]*8+["DWELL","STANDBY"])
    g=make(api)
    progress=Mock()
    g.startup_sample(progress)
    progress.assert_called_once()
    assert len(g.q)==16 and g.status["downstream"]["state"]=="DWELL"
    assert api.timeout==15 and [n for n,_ in api.calls]==["get_status"]*9+["get_joint_state","get_gripper_state"]
    with pytest.raises(ValueError,match="STANDBY"):
        g.sample()
    assert not api.actions()


def test_standby_timeout(monkeypatch):
    now=[0.]
    monkeypatch.setattr(gripper,"time",SimpleNamespace(monotonic=lambda:now[0]))
    api=delayed(["STANDBY"])
    g=make(api)
    def sleep(dt):
        now[0]+=dt
    g.sleep=sleep
    with pytest.raises(ValueError,match="同步超时"):
        g.startup_sample(lambda x:None)
    assert now[0]==pytest.approx(2.) and api.timeout==15
    assert all(name=="get_status" for name,args in api.calls)


@pytest.mark.parametrize("state,patch",[
    ("FAULT",{}),("ERROR",{}),("SUSPENDED",{}),("STANDBY",{"authorized":False}),
    ("STANDBY",{"active_source":"other"}),("STANDBY",{"available":False})])
def test_no_wait_on_unsafe_status(state,patch):
    api=delayed([state,"DWELL"])
    api.down.update(patch)
    with pytest.raises(ValueError):
        make(api).startup_sample(lambda _:pytest.fail("unexpected wait"))
    assert api.calls==[("get_status",{})] and api.timeout==15


def test_cancel_during_sync():
    api=delayed(["STANDBY","DWELL"])
    g=make(api)
    def cancel():
        if api.calls:
            raise InterruptedError()
    g.cancel=cancel
    with pytest.raises(InterruptedError):
        g.startup_sample(lambda _:None)
    assert api.calls==[("get_status",{})] and api.timeout==15


@pytest.fixture
def rig(tmp_path,monkeypatch):
    state=SimpleNamespace(apis=[],started=[],stops=0,ack=True,before_launch=False,packets=[])
    class Stub:
        def __init__(self,folder,*a):
            self.folder=folder
            self.jobs={}
        def start(self,*a):
            if state.before_launch:
                raise ValueError("已有控制进程")
            state.started.append(self.folder)
            self.jobs={"hardware":True}
            return state.apis.pop(0)
        def check(self):pass
        def shutdown(self):
            state.stops+=1
            self.jobs.clear()
            return state.ack
    monkeypatch.setattr(grip_worker,"Stack",Stub)
    monkeypatch.setattr(grip_worker,"profile",lambda:(tmp_path,{},PARAM))
    monkeypatch.setattr(grip_worker,"Grippers",lambda a,p,f,c:Grippers(a,p,f,c,lambda:p,lambda _:None))
    state.s=Session(state.packets.append,lambda:None,tmp_path)
    return state


def command(s,op="start16"):
    s.action(dict(op=op,generation=s.generation,confirmed=True))


def test_failed_then_reconnect_in_same_window(rig,app,monkeypatch):
    monkeypatch.setattr(QProcess,"start",lambda *a:None)
    w=Window("grip")
    w.send=Mock()
    s=rig.s
    bad=delayed(["STANDBY","FAULT"])
    good=delayed(["STANDBY","DWELL"])
    rig.apis=[bad,good]
    try:
        w.show()
        app.processEvents()
        w.render(s.packet())
        w.grip_confirm.click()
        w.grip_start.click()
        assert w.send.call_count==1 and not w.grip_confirm.isChecked()
        s.action(dict(op="start16",**w.send.call_args.kwargs))
        for packet in rig.packets:
            w.render(packet)
        w.render(s.packet())
        assert rig.stops==1 and s.lock is None and s.fault and s.packet()["can_start"]
        assert "重连" in w.grip_start.text() and not w.grip_start.isEnabled()
        assert "FAULT" in w.grip_log.toPlainText()
        w.grip_confirm.click()
        for _ in range(3):w.render(s.packet())
        assert w.grip_start.isEnabled() and not w.grip_go.isEnabled()
        w.grip_start.click()
        w.grip_start.click()
        assert w.send.call_count==2 and w.send.call_args.kwargs["generation"]==1
        s.action(dict(op="start16",**w.send.call_args.kwargs))
        w.render(s.packet())
        assert not w.grip_confirm.isChecked() and not w.grip_go.isEnabled()
        assert s.ready and not s.fault and not s.diagnostic and not s.packet()["can_start"]
        assert len(set(rig.started))==2 and not bad.actions() and not good.actions()
        with pytest.raises(ValueError):
            s.action(dict(op="start16",generation=0,confirmed=True))
        command(s,"shutdown")
        assert rig.stops==2 and s.packet()["can_start"] and not s.packet()["q"]
        assert s.lock is None and s.grip is None
    finally:
        w.close()


def test_shutdown_unconfirmed_blocks_even_if_jobs_exited(rig):
    rig.ack=False
    rig.apis=[delayed(["FAULT"])]
    command(rig.s)
    assert not rig.s.packet()["can_start"] and "失能未确认" in rig.s.fault
    with pytest.raises(ValueError,match="禁止重复启动"):
        command(rig.s)
    assert len(rig.started)==rig.stops==1
    rig.s.lock.close()


def test_preflight_and_runtime_recovery(rig):
    rig.before_launch=True
    s=rig.s
    command(s)
    assert s.packet()["can_start"] and s.lock is None and not rig.stops
    rig.before_launch=False
    rig.apis=[Api(),Api()]
    command(s)
    assert s.ready
    s.fail(ValueError("STANDBY"))
    assert not s.packet()["can_start"]
    command(s,"shutdown")
    assert s.fault and s.packet()["can_start"]
    command(s)
    assert s.ready and not s.fault and s.generation==4
    command(s,"shutdown")


def test_specific_diagnosis():
    for fault in ("使能后 MCP 状态同步超时 · STANDBY","原厂 Move 未就绪或未 enable · STANDBY"):
        info=report(fault)
        assert "MCP" in info["title"] and "重连" in info["advice"]
