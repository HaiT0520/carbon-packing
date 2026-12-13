"""No test starts a driver. Vendor transports and launches are test doubles."""
from pathlib import Path
from unittest.mock import Mock
from types import SimpleNamespace
import json
import pytest

from console.gripper import Grippers, PARAMS, sequence, profile
from console.grip_worker import Session
from console.model import NAMES, MODES, GRIP
from console.motion import Engine, simulated_start
from console import vendor_stack, grip_worker
from console.gui import Window

PARAM = dict(zip(PARAMS, (.0125, .0125, .25)))
DOWN = dict(available=True, state="DWELL", active_source="lite_move_controller", authorized=True)


class Api:
    def __init__(self, phase="done", reason="", error=0):
        self.calls = []
        self.armed = False
        self.phase, self.reason, self.error = phase, reason, error
        self.commands = {n: dict(phase="idle") for n in ("left","right")}
        self.q = simulated_start()
        self.down = DOWN.copy()
        self.age = .01

    def call(self, name, args):
        self.calls.append((name, args))
        if name == "arm":
            assert args == {"confirm":True}
            self.armed = True
        elif name == "stop":
            self.armed = False
        elif name == "get_joint_state":
            return dict(ok=True, age_s=self.age, joints={n:dict(position=v) for n,v in self.q.items()})
        elif name == "get_gripper_state":
            return dict(ok=True, command=self.commands, grippers={
                n:dict(opening_m=self.q[n+"_gripper"]) for n in self.commands})
        elif name == "set_gripper":
            assert self.armed
            side, opening = args["arm"],args["opening_m"]
            self.commands[side] = dict(phase=self.phase,aborted=self.reason,target_m=opening)
            self.q[side+"_gripper"] = opening+self.error/2000
        else:
            assert name == "get_status"
        return dict(ok=True, status=dict(armed=self.armed,stopped=not self.armed,downstream=self.down))

    def actions(self):
        return [(n,a) for n,a in self.calls if not n.startswith("get_")]


def make(api):
    return Grippers(api, PARAM, lambda *args:None, lambda:None, lambda:PARAM, lambda t:None)


def test_single():
    a=Api()
    make(a).run(sequence("right",30.5,False),lambda e:None)
    assert a.actions()==[("arm",{"confirm":True}),("set_gripper",{"arm":"right","opening_m":.01525}),("stop",{})]


def test_double():
    a=Api()
    make(a).run(sequence("both",5,True),lambda e:None)
    assert [(x["arm"],x["opening_m"]) for n,x in a.calls if n=="set_gripper"]==[
        (side,g) for side in ("left","right") for g in (.0025,.047,.0025)]
    assert a.actions()[-1]==("stop",{})


@pytest.mark.parametrize("gap",[-1,94.1,True,float('nan'),float('inf')])
def test_invalid_gap(gap):
    with pytest.raises(ValueError):
        sequence("both",gap,False)


@pytest.mark.parametrize("state",["FAULT","ERROR","SUSPENDED","STANDBY"])
def test_no_enable(state):
    a=Api()
    a.down["state"]=state
    with pytest.raises(ValueError):
        make(a).run(sequence("left",5,False),lambda e:None)
    assert not a.actions()


@pytest.mark.parametrize("phase,reason,error",[
    ("aborted","no-follow",0),("aborted","endpoint mismatch",5.1),("aborted","torque",0),
    ("contact","",0),("stale_feedback","",0),("no_feedback","",0)])
def test_abort(phase,reason,error):
    a=Api(phase,reason,error)
    with pytest.raises(ValueError):
        make(a).run(sequence("both",5,True),lambda r:None)
    assert [n for n,_ in a.actions()]==["arm","set_gripper","stop"]


def test_accepted_abort_keeps_raw():
    a=Api("aborted","endpoint gap",-1)
    results=[]
    make(a).run(sequence("left",5,True),lambda x:results.append(x.copy()))
    assert [n for n,_ in a.actions()]==["arm","set_gripper","stop"]*3
    assert results[-1]["phase"]=="aborted" and results[-1]["endpoint_accepted"]


def test_cancel():
    a=Api("moving")
    g=make(a)
    def abort():
        if any(n=="set_gripper" for n,_ in a.calls):
            raise InterruptedError()
    g.cancel=abort
    with pytest.raises(InterruptedError):
        g.run(sequence("both",5,True),lambda r:None)
    assert [n for n,_ in a.actions()]==["arm","set_gripper","stop"]


def test_speed_mismatch():
    a=Api()
    g=make(a)
    g.check_params=lambda:{**PARAM,PARAMS[0]:.02}
    with pytest.raises(ValueError):
        g.run(sequence("left",5,False),lambda r:None)
    assert not a.actions()


def test_stale():
    a=Api()
    a.age=1
    with pytest.raises(ValueError):
        make(a).run(sequence("left",5,False),lambda r:None)
    assert not a.actions()


def test_live_retired():
    assert "live" not in MODES
    with pytest.raises(ValueError):
        Engine("live",0)


def test_confirm_generation(tmp_path,monkeypatch):
    s=Session(lambda *_:None,lambda:None,tmp_path)
    start=Mock()
    monkeypatch.setattr(s,"activate",start)
    for c in [dict(op="start16",generation=0),dict(op="start16",generation=-1,confirmed=True)]:
        with pytest.raises(ValueError):
            s.action(c)
    assert not start.called
    s.action(dict(op="start16",generation=0,confirmed=True))
    assert start.call_count==1


def test_archive():
    project=Path.home()/"物理智能黑客松"
    report=project/"records/gripper-speed-20261212/result-12.5.json"
    if not report.exists():
        pytest.skip("requires operator's local records")
    result=json.loads(report.read_text())
    archive=project/result["source_log"]
    if not archive.exists():
        pytest.skip("missing local log")
    data=[json.loads(l) for l in archive.read_text().splitlines()]
    frames=[]
    target=None
    for event in data:
        if event["tool"]=="set_gripper":
            target=event["arguments"]
        if event["tool"]=="get_gripper_state" and target:
            frames.append((target,event["result"]))
            if event["result"]["command"][target["arm"]]["phase"]!="moving":
                target=None
    class Archive(Api):
        def call(self, name, args):
            if name=="get_gripper_state" and self.armed:
                expected,r=frames.pop(0)
                assert self.actions()[-1]==("set_gripper",expected)
                return r
            return super().call(name,args)
    a=Archive()
    records=[]
    g=make(a)
    g.run(sequence("both",5,True),lambda x:records.append(x.copy()))
    final=[r for r in records if r['phase']=="done" or r['endpoint_accepted']]
    assert not frames and len(final)==6
    for v,r in zip(final,result["segments"],strict=True):
        assert (v["side"],v["target_mm"],v["phase"])==(r["side"],r["target_gap_mm"],r["phase"])
        assert v["measured_mm"]==pytest.approx(r["measured_gap_mm"])
    print("实测记录回放", [(r['side'],round(r['measured_mm'],2),r['phase']) for r in final])


def test_shutdown_call(tmp_path,monkeypatch):
    stack=vendor_stack.Stack(tmp_path,lambda:None,lambda t:None)
    stack.jobs={"hardware":SimpleNamespace(poll=lambda:0)}
    (tmp_path/"hardware.log").write_text("")
    fake=Mock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr(vendor_stack.subprocess,"run",fake)
    assert stack.shutdown() is False
    assert fake.call_args.args[0][-2:]==["-y","--disable-motors"]


def test_ui(app,monkeypatch):
    from PyQt5.QtTest import QTest
    w=Window()
    try:
        w.show()
        QTest.qWait(400)
        assert w.mode=="sim" and not w.grip_start.isEnabled()
        dispatch=Mock()
        monkeypatch.setattr(w,"send",dispatch)
        w.mode="grip"
        w.tabs.setCurrentIndex(4)
        w.s=dict(mode="grip",generation=1,ready=True,active=True,q=simulated_start(),goal={},state="测试")
        w.render(w.s)
        w.grip_side.setCurrentIndex(2)
        w.gap.setValue(40)
        w.grip_slider.setValue(305)
        assert not w.grip_go.isEnabled() and not dispatch.called
        w.grip_confirm.setChecked(True)
        w.grip_go.click()
        dispatch.assert_called_once_with("grip",generation=1,confirmed=True,cycle=False,side="both",gap=30.5)
        assert not w.grip_go.isEnabled()
    finally:
        monkeypatch.undo()
        w.grip_sent=None
        w.mode="sim"
        w.close()
        QTest.qWait(400)


@pytest.mark.parametrize("failure", [False,True])
def test_vendor_order(monkeypatch,tmp_path,failure):
    # Mock *all* process / network boundaries. No probing or launching.
    import sys
    from unittest.mock import MagicMock
    for module,attr in [("rclpy","init"),("move_msgs.msg","MoveStatus"),("std_srvs.srv","Trigger")]:
        monkeypatch.setitem(sys.modules,module,SimpleNamespace(**{attr:object()}))
    monkeypatch.setenv("ROS_AUTOMATIC_DISCOVERY_RANGE","LOCALHOST")
    monkeypatch.setenv("ROS_DOMAIN_ID","18")
    monkeypatch.setattr(vendor_stack,"REPO",tmp_path)
    (tmp_path/"tools").mkdir()
    for name in ("wait_stack_ready.sh","safe_stop.sh"):
        (tmp_path/"tools"/name).touch()
    (tmp_path/"dummy").touch()
    order=[]
    monkeypatch.setattr(vendor_stack,"idle",lambda:order.append("idle"))
    monkeypatch.setattr(vendor_stack,"move_ready",lambda f,enable=False:order.append("enable" if enable else "standby"))
    sock=MagicMock()
    sock.return_value.__enter__.return_value.connect_ex.return_value=0
    monkeypatch.setattr(vendor_stack.socket,"socket",sock)
    api=Api()
    monkeypatch.setattr(vendor_stack,"client",lambda b,h:api)
    monkeypatch.setattr(vendor_stack,"read_params",lambda:{**PARAM,PARAMS[0]:.02} if failure else PARAM)
    def launch(stack,name,path):
        order.append(name)
        return SimpleNamespace(poll=lambda:0 if name=="ready" else None,returncode=0)
    monkeypatch.setattr(vendor_stack.Stack,"launch",launch)
    stack=vendor_stack.Stack(tmp_path,lambda:None,lambda t:None)
    args=[tmp_path,{"credentials_location":"dummy"},PARAM]
    if failure:
        with pytest.raises(ValueError):
            stack.start(*args)
    else:
        assert stack.start(*args) is api
    assert order==["idle","hardware","ready","move","standby","mcp"]+([] if failure else ["enable"])
    assert not api.actions()


def test_control_session(monkeypatch,tmp_path):
    api=Api()
    class FakeStack:
        def __init__(self,*a):
            self.jobs={}
        def start(self,*a):
            self.jobs={"mock":True}
            return api
        def check(self): pass
        def shutdown(self):
            self.jobs={}
            return True
    monkeypatch.setattr(grip_worker,"Stack",FakeStack)
    monkeypatch.setattr(grip_worker,"profile",lambda:(tmp_path,{},PARAM))
    monkeypatch.setattr(grip_worker,"Grippers",lambda a,p,f,c:Grippers(a,p,f,c,lambda:p,lambda t:None))
    s=Session(lambda p:None,lambda:None,tmp_path)
    s.action(dict(op="start16",generation=0,confirmed=True))
    assert s.ready and len(s.packet()["q"])==16 and not api.actions()
    s.action(dict(op="grip",generation=1,confirmed=True,side="both",cycle=True,gap=5))
    assert s.ready and len(s.records)==6 and not api.armed
    s.action(dict(op="shutdown",generation=2,confirmed=True))
    assert not s.ready and not s.packet()["active"]


def test_stop_unconfirmed():
    api=Api()
    call=api.call
    api.call=lambda n,a:{"ok":False} if n=="stop" else call(n,a)
    g=make(api)
    with pytest.raises(ValueError):
        g.run(sequence("both",5,False),lambda r:None)
    assert g.uncertain
    with pytest.raises(ValueError):
        g.run(sequence("right",5,False),lambda r:None)
