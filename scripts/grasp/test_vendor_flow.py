import json
import cv2
import numpy as np
import pytest
from vendor_flow import Round, track, alignment, calib, flow_gate, phase_ok
from phone_grid import model, render

K=np.array([[500.,0,320],[0,500.,240],[0,0,1.]])
D=np.zeros(5)

def test_board(tmp_path):
    p=tmp_path/'board.json'
    p.write_text(json.dumps(model(129)))
    b=calib.Board(str(p))
    _,ids=calib.detect(cv2.resize(render(),(470,290)),b)
    assert sorted(ids)==list(range(15))
    obj,_,_=b.object_points(ids)
    assert np.allclose(np.ptp(obj,axis=0),[.129,.075,0])

def test_replay():
    rng=np.random.default_rng(1)
    texture=rng.integers(0,255,(100,100),dtype=np.uint8)
    mask=np.zeros((480,640),np.uint8)
    mask[190:290,270:370]=255
    views=[]
    for i in range(7):
        img=np.zeros_like(mask)
        img[190:290,270-10*i:370-10*i]=texture
        views.append((img,np.array([i*.01,0.,0.]),np.eye(3)))
    args=([320,240],mask,K,D,.42)
    tri=track(views,*args,depth_ok=True)
    assert tri['ok'] and np.allclose(tri['point_m'],[0,0,.5],atol=.001)
    assert tri['target_m'][2]==.42 and phase_ok('tri',tri)
    assert track(views,*args,depth_ok=False)['target_m'] is None
    with pytest.raises(ValueError,match='did not move'):
        track([views[0]]*3,*args,depth_ok=True)
    assert alignment(7.5,([0,0,.3],np.eye(3)),(np.zeros(3),np.eye(3)),K,330)==pytest.approx(1.5)

def pre(run):
    assert run.record('detect',unique=True,rgbd=True,table_stable=True)
    assert run.record('plan',arm_selected=True,approach_checked=True,withdrawal_checked=True)
    assert run.record('demo',stable=True,wrist_fresh=True)
    with pytest.raises(flow_gate.GateRefused):
        run.require('pre')
    assert run.record('tri',ok=True,depth_ok=True,xy_source='triangulate',ray_gap_mm=1,
                      match_min=.9,n_features=14,target_m=[.15,-.35,.6])
    assert run.record('pre',aligned=True,depth_confirmed=True,clear=True,descent_checked=True,
                      err_m=.01,lateral_mm=1.)
    with pytest.raises(ValueError):
        run.require('close')

def test_grasp(tmp_path):
    r=Round(tmp_path/'run')
    pre(r)
    assert r.record('contact',enclosed=True,contact_confirmed=True,stationary=True)
    assert r.record('close',held=True,feedback_ok=True,object_between_fingers=True,
                    open_mm=93.,held_mm=82.7,matches_object=True,aborted=False)
    with pytest.raises(ValueError):
        r.require('retreat')
    assert r.record('lift',object_moved_with_gripper=True,opening_consistent=True)
    with pytest.raises(ValueError):
        r.require('retreat')
    assert r.record('place',supported=True,released=True,verified=True)
    assert r.record('retreat',clear=True,returned=True)
    assert r.record('down',left_disabled=True,right_disabled=True,shutdown=True,quiet=True)
    assert json.loads((r.folder/'state.json').read_text())['flow']['step']=='down'

def test_no_contact(tmp_path):
    r=Round(tmp_path/'run')
    pre(r)
    assert not r.record('contact',contact_confirmed=False)
    with pytest.raises(flow_gate.GateRefused):
        r.require('close')

def test_abort(tmp_path):
    r=Round(tmp_path/'run')
    pre(r)
    assert r.record('contact',enclosed=True,contact_confirmed=True,stationary=True)
    assert not r.record('close',held=True,feedback_ok=True,object_between_fingers=True,
                        open_mm=93.,held_mm=82.7,matches_object=True,aborted=True)
    for key in ['lift','retreat','place','detect']:
        with pytest.raises(ValueError):r.require(key)
    r.require('down')


def test_charuco(tmp_path):
    from charuco_scale import layout,detect
    from board_wrist import observation
    board=dict(kind='charuco',dict=5,ydown=True,square_mm=30.,marker_mm=22.5,layout=layout())
    p=tmp_path/'test.json'
    p.write_text(json.dumps(board))
    img=np.full((720,1280),255,np.uint8)
    for key,(x,y) in layout().items():
        u,v=x*68+223,y*68+55
        img[v:v+51,u:u+51]=cv2.aruco.drawMarker(cv2.aruco.getPredefinedDictionary(5),int(key),51)
    assert len(detect(img)[1])==54
    assert observation(img,calib.Board(str(p)))['n']==54


def test_wrong_mode():
    from board_wrist import observation
    with pytest.raises(ValueError):
        observation(np.zeros((480,640),np.uint8),None)


def test_plan_width_forwarding(monkeypatch):
    from lite_grasp_agent import pipeline
    from vendor_plan import compare
    seen=[]
    def fake_plan(t,**kwargs):
        seen.append(kwargs['opening_mm'])
        return {'ok':True}
    monkeypatch.setattr(pipeline,'plan',fake_plan)
    monkeypatch.setattr(pipeline,'choose_arm_strategy',lambda target,**kw:pipeline.plan(target,arm='left'))
    for mm in (94,83):
        result=compare(dict(extent_short_m=.081,height_m=.075),mm)
        assert result['comparison']['graspable']['ok']==(mm==94)
    assert seen==[94,83]


def test_usb_epoch(tmp_path):
    from vendor_flow import camera_epoch
    node=tmp_path/'video10'
    node.touch()
    cam=dict(device='USB-B',resolved_device=str(node),reconnects=0)
    a=camera_epoch({'B':cam})
    node.rename(tmp_path/'old')
    node.touch()
    b=camera_epoch({'B':cam})
    assert a!=b
    cam['reconnects']=1
    assert b!=camera_epoch({'B':cam})


def test_vendor_handeye(monkeypatch,tmp_path):
    # Synthetic board rigidly fixed in world. Recover a known angled wrist mount.
    monkeypatch.setenv('LITE_CALIB_OUT',str(tmp_path))
    from lite_calib_agent import core
    rng=np.random.default_rng(49)
    def pose(r,t):
        return core.T_of(cv2.Rodrigues(np.array(r,float))[0],np.array(t))
    cam=pose([.25,.07,-.05],[.02,-.04,.08])
    board=pose([0,.02,.1],[.025,.012,.53])
    wrists=[pose(rng.uniform(-.4,.4,3),rng.uniform(-.1,.1,3)) for _ in range(16)]
    views=[np.linalg.inv(w@cam)@board for w in wrists]
    out=core.handeye_methods(*[v for poses in (wrists,views)
                             for v in ([m[:3,:3] for m in poses],[m[:3,3:] for m in poses])])
    assert len(out)==5
    assert all(np.allclose(m['X'],cam,atol=1e-5) for m in out.values())


def test_offline_camera_preserves_fault(tmp_path,monkeypatch):
    import vendor_flow
    monkeypatch.setattr(vendor_flow,'check',lambda:dict(cameras={
        'hand_b':dict(online=False,error='USB disconnect')}))
    with pytest.raises(ValueError,match='hand_b'):
        vendor_flow.observe(tmp_path/'probe')
    failure=json.loads((tmp_path/'probe/report.json').read_text())
    assert 'hand_b' in failure['error'] and not failure['stable']
    assert not failure['execution_allowed']
