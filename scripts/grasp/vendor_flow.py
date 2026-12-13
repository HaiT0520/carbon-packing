"""Prime Lite v1.0.0 adapter. Sensing, geometry and phase evidence only.
Never starts the vendor stack or handles an actuator. Distances in m unless marked.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from urllib.request import urlopen

import cv2
import numpy as np
from side_view import intersect_rays, trio
from visual_feedback import yellow

WS = Path.home() / 'Projects/lite_hackthon_repo/lite_ws'
G = WS / '.dsh/skills/lite-grasp'
C = G.parent / 'lite-camera-calibration'
sys.path[:0] = [str(G), str(G/'scripts'), str(C)]
import preflight
import flow_gate
import finger_line
from lite_grasp_agent import calib


def status():
    with urlopen('http://127.0.0.1:8770/api/status', timeout=2) as r:
        data = json.load(r)
    if data['service'] != 'prime-lite-camera-monitor':
        raise ValueError('unexpected camera service')
    return {c['id']:c for c in data['cameras']}


def camera_epoch(cams):
    # A recovered USB device can keep its by-path and even its video number.
    for name,c in cams.items():
        if not c.get('online',True) or not c.get('resolved_device'):
            raise ValueError(f"{name} offline: {c.get('error')}")
    return {k:(c['device'],c['resolved_device'],c['reconnects'],
               Path(c['resolved_device']).stat().st_ino)
            for k,c in cams.items()}


def check():
    ok, items, reasons = preflight.calib_check()
    can = preflight.can_ensure(bring_up=False)
    cams = status()
    return dict(execution_allowed=False, domain=os.getenv('ROS_DOMAIN_ID'),
                calibration=ok, checks=items, calibration_errors=reasons,
                handeye=preflight.HANDEYE, urdf=preflight.URDF, can=can,
                cameras=cams, wrist_modes_match=all(cams[k]['size']==[1280,720]
                    for k in ('hand_a','hand_b')))


def observe(folder, board_path=None):
    folder.mkdir(parents=True,exist_ok=False)
    try:
        return _observe(folder,board_path)
    except (ValueError,OSError,cv2.error) as exc:
        failure=dict(execution_allowed=False,stable=False,error=str(exc),
                     phase='preview',next_step='inspect_capture')
        (folder/'report.json').write_text(json.dumps(failure,ensure_ascii=False,indent=2))
        raise


def _observe(folder,board_path):
    before=check()
    epoch=camera_epoch(before["cameras"])
    board=calib.Board(str(board_path)) if board_path else None
    if board and Path.home()/'.calib' not in folder.resolve().parents:
        raise ValueError('Use ~/.calib for board observations')
    rows=[]
    counts=None
    for i in range(3):
        if i: time.sleep(.2)
        frames,counts,age=trio(counts)
        row={'frames':counts,'age_ms':age,'codes':{}}
        for name,img in frames.items():
            if not cv2.imwrite(str(folder/f'{name}-{i}.png'),img):
                raise OSError(name)
            if board:
                corners,ids=calib.detect(img,board)
                row['codes'][name]=[n for n in ids if n in board.layout]
        row['yellow']=yellow(frames['head'])
        rows.append(row)
    after=status()
    stable=epoch==camera_epoch(after) and all(c['frames']>=counts[k] for k,c in after.items())
    # A colour candidate does not establish a 3D target or confirm a grasp.
    report=dict(before, samples=rows, stable=stable,phase='board' if board else 'preview',
                next_step='check_usb' if not stable else ('calibrate' if not before['calibration'] else 'review_rgbd'))
    (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
    return report


def track(views, xy, mask, K, D, z_top, *, depth_ok):
    """Same wrist, same stationary feature. views = (grey, optical origin, world_R_camera).
    Caller supplies measured FK per exposure and an independent depth check.
    """
    from lite_grasp_agent import pipeline as p
    if len(views)<3 or mask.shape!=views[0][0].shape or mask.dtype!=np.uint8:
        raise ValueError('Expected a target mask and multiple wrist images')
    grey=views[0][0]
    x,y=np.rint(xy).astype(int)
    if not (0<=x<grey.shape[1] and 0<=y<grey.shape[0] and mask[y,x]):
        raise ValueError('Point outside target')
    pts=cv2.goodFeaturesToTrack(grey,140,.01,4,mask=mask)
    if pts is None or len(pts)<8:
        raise ValueError('Insufficient target features')
    src=cur=pts.reshape(-1,2)
    origins,dirs,scores=[],[],[]
    uv=np.asarray(xy,float)
    for i,(img,pt,R) in enumerate(views):
        pt,R=np.asarray(pt,float),np.asarray(R,float)
        if (img.shape!=grey.shape or pt.shape!=(3,) or R.shape!=(3,3)
            or not np.allclose(R.T@R,np.eye(3),atol=1e-6) or np.linalg.det(R)<0):
            raise ValueError('Invalid camera observation')
        if i:
            if np.linalg.norm(pt-origins[-1])<.002:
                raise ValueError('Wrist did not move')
            nxt,good=p._klt_track(grey,img,cur)
            if nxt is None or good.sum()<8:
                raise ValueError('Lost target')
            src,cur=src[good],nxt[good]
            M,inliers=cv2.estimateAffinePartial2D(src,cur,method=cv2.LMEDS)
            if M is None or inliers.sum()<8:
                raise ValueError('Unreliable feature transform')
            keep=inliers.ravel().astype(bool)
            src,cur=src[keep],cur[keep]
            H=np.vstack([M,[0,0,1]])
            err=np.median(np.linalg.norm(p._homog_pts(H,src)-cur,axis=1))
            scores.append(float(np.clip(1-err/16,0,1)))
            uv=p._homog_pts(H,[xy])[0]
            if not (0<=uv[0]<img.shape[1] and 0<=uv[1]<img.shape[0]):
                raise ValueError('Target left image')
        grey=img
        origins.append(pt)
        dirs.append(R@p._ray_from_px(*uv,K,D))
    fit=intersect_rays(origins,dirs)
    gap=fit['max_ray_distance_m']*1000
    ok=bool(gap<=20 and min(scores)>=.5 and depth_ok is True and np.isfinite(z_top))
    return dict(fit,ok=ok,ray_gap_mm=gap,match_min=min(scores),n_features=len(cur),
                depth_ok=depth_ok,xy_source='triangulate' if ok else None,
                target_m=fit['point_m'][:2]+[float(z_top)] if ok else None)


def camera_views(arm, samples):
    """Samples are 720p wrist greys and 7 fresh joint radians in vendor order."""
    from lite_grasp_agent import perception
    if arm not in ('left','right') or not preflight.calib_check()[0]:
        raise ValueError('Missing paired intrinsics/extrinsics')
    kin=perception.Kin(preflight.URDF,arm)
    intr=perception.wrist_intr(arm)
    if Path(intr['source']).resolve()!=Path(preflight.HANDEYE).resolve():
        raise ValueError('Mismatched intrinsics source')
    views=[]
    for image,q in samples:
        q=np.asarray(q,float)
        if image.shape!=(720,1280) or q.shape!=(7,) or not np.isfinite(q).all():
            raise ValueError('Expected 720p observation and matching named joints')
        views.append((image,*kin.fk(q,arm+'_wrist_camera_link')))
    return views,intr['K'],intr['D']


def alignment(lateral_mm,tip_pose,cam_pose,K,rectified_u):
    r=finger_line.finger_line_offset(*tip_pose,*cam_pose,K,rectified_u)
    if not r['ok'] or not np.isfinite([lateral_mm,r['d_x_m']]).all():
        raise ValueError('Unusable finger observation')
    return finger_line.lateral_wrt_finger_line(lateral_mm,r['d_x_m'])


def phase_ok(phase,e):
    """Evidence contract for this machine. No command, gains or force overrides."""
    required={
        'detect':'unique rgbd table_stable',
        'plan':'arm_selected approach_checked withdrawal_checked',
        'demo':'stable wrist_fresh',
        'tri':'ok depth_ok',
        'pre':'aligned depth_confirmed clear descent_checked',
        'contact':'enclosed contact_confirmed stationary',
        'close':'held feedback_ok object_between_fingers',
        'lift':'object_moved_with_gripper opening_consistent',
        'place':'supported released verified',
        'retreat':'clear returned',
        'down':'left_disabled right_disabled shutdown quiet',
    }
    if any(e.get(k) is not True for k in required[phase].split()):
        return False
    if phase=='tri':
        return (e.get('xy_source')=='triangulate' and 0<=e['ray_gap_mm']<=20
                and .5<=e['match_min']<=1 and e['n_features']>=8
                and np.shape(e['target_m'])==(3,) and bool(np.isfinite(e['target_m']).all()))
    if phase=='pre':
        return 0<=e['err_m']<=.020 and abs(e['lateral_mm'])<=4
    if phase=='close':
        return (e.get('aborted') is False and
                0<e['held_mm']<e['open_mm']<=94 and e['matches_object'] is True)
    return True


class Round:
    """One new in-memory session. Never reconstruct permissions from a log."""
    def __init__(self,folder):
        self.folder=Path(folder)
        self.folder.mkdir(exist_ok=False,parents=True)
        self.gate=flow_gate.Gate(str(self.folder/'state.json'))
        self.st={}
        self.pending='contact'
        self.fault=False

    def require(self,phase):
        if self.pending=='lift' and phase not in ('lift','down'):
            raise ValueError('Object may still be held')
        if self.st.get('flow',{}).get('step')=='grasp' and self.st['flow']['ok'] and phase not in ('place','down'):
            raise ValueError('No empty retreat with a payload')
        if self.fault and phase!='down':
            raise ValueError('Fault, stop only')
        if phase in ('contact','close','lift'):
            self.gate.require('grasp',self.st)
            if phase!=self.pending:
                raise ValueError('Missing grasp evidence')
        elif phase in ('detect','plan','demo','tri','pre','place','retreat','down'):
            self.gate.require(phase,self.st)
            if self.pending!='contact' and phase not in ('down','retreat'):
                raise ValueError('Unfinished grasp')
        else:
            raise ValueError('Unsupported phase')

    def record(self,phase,**e):
        self.require(phase)
        try:
            ok=phase_ok(phase,e)
        except (KeyError,TypeError,ValueError):
            ok=False
        if e.get('fault') or (phase in ('close','lift','place') and not ok):
            self.fault=True
        ok=bool(ok and (phase=='down' or not self.fault))
        with (self.folder/'evidence.jsonl').open('a') as fp:
            print(json.dumps(dict(phase=phase,ok=ok,evidence=e),allow_nan=False),file=fp)
        if ok and phase in ('contact','close'):
            self.pending={'contact':'close','close':'lift'}[phase]
        else:
            key='grasp' if phase in ('contact','close','lift') else phase
            self.gate.record(key,ok,self.st)
            self.pending='contact'
            (self.folder/'state.json').write_text(json.dumps(self.st,indent=2))
        return ok


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--observe',type=Path)
    p.add_argument('--board',type=Path)
    a=p.parse_args()
    print(json.dumps(observe(a.observe,a.board) if a.observe else check(),
                     ensure_ascii=False,indent=2))
