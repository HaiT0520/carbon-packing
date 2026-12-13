"""Observation and phase decisions. No driver access or automatic actuation."""
from dataclasses import dataclass
from urllib.request import urlopen
from wrist_local import feature
import json
import time
import cv2
import numpy as np


def read_pair(last=None):
    return read_views(('head','hand_b'),last)


def read_views(ids, last=None):
    """Read the existing monitor only. No camera ownership or new service.
    Frame counters bracket JPEG reads, not synchronized exposure timestamps.
    """
    def get(path):
        with urlopen('http://127.0.0.1:8770/'+path, timeout=.4) as r:
            return r.read()

    def status():
        cams = {c['id']: c for c in json.loads(get('api/status'))['cameras']}
        return {k:cams[k] for k in ids}

    started = time.monotonic()
    before = status()
    frames = {}
    for k in before:
        try:
            frames[k] = cv2.imdecode(np.frombuffer(get('snapshot/'+k),np.uint8),1)
        except (OSError,cv2.error) as exc:
            raise ValueError(f'Camera snapshot failed for {k}: {exc}') from exc
    after = status()
    for k,c in before.items():
        if (not c['online'] or not after[k]['online'] or c['dark'] or after[k]['dark']
                or c['frames'] <= (last or {}).get(k,-1) or after[k]['frames'] < c['frames']
                or after[k]['reconnects'] != c['reconnects']):
            raise ValueError('Stale or unavailable camera '+k)
        if frames[k] is None or frames[k].shape != (480,640,3):
            raise ValueError('Missing image or changed camera mode')
    return frames, {k:v['frames'] for k,v in after.items()}, {
        k:c['age_ms']+1000*(time.monotonic()-started) for k,c in before.items()}


def yellow(image, wrist=False):
    if image is None or image.shape != (480,640,3):
        return None
    hsv = cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    # Wrist auto-exposure makes the wooden tabletop look yellow.
    low = (18,135,230) if wrist else (19,105,110)
    m = cv2.inRange(hsv,low,(36,255,255))
    m = cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    _,_,stats,centres = cv2.connectedComponentsWithStats(m)
    ids = np.flatnonzero(stats[1:,4] > 500)+1
    if len(ids)!=1:
        return None
    x,y,w,h,_ = stats[ids[0]]
    if min(x,y)<=0 or x+w>=640 or y+h>=480:
        return None
    out=dict(center=centres[ids[0]].tolist(), box=[int(i) for i in (x,y,w,h)])
    if not wrist:
        # Only an unambiguous interior green patch is useful as a second landmark.
        green=cv2.inRange(hsv[y:y+h,x:x+w],(39,60,45),(94,255,255))
        green=cv2.morphologyEx(green,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
        count,_,boxes,points=cv2.connectedComponentsWithStats(green)
        if count==2:
            u,v,a,b,_=boxes[1]
            if u>0 and v>0 and u+a<w and v+b<h:
                out['stem']=(points[1]+[x,y]).tolist()
    return out


def jaw_view(image):
    """Pixel evidence only. The visible patch may be cropped by a finger."""
    spot = yellow(image,True)
    if spot is None:
        return dict(state='lost_or_ambiguous')
    h,s,v = cv2.split(cv2.cvtColor(image,cv2.COLOR_BGR2HSV))
    red = ((h<=9)|(h>=170)) & (s>120) & (v>65)
    # Open left fingers in the fixed 640x480 B camera, inner edges at the tips.
    band = red[308:334].sum(0)>6
    left = np.flatnonzero(band[:280])
    right = np.flatnonzero(band[355:])+355
    if not len(left) or not len(right):
        return dict(state='missing_fingers')
    l,r = int(left[-1]),int(right[0])
    x,y,w,h = spot['box']
    dx = spot['center'][0]-(l+r)/2
    if x<=l or x+w>=r:
        state='left_overlap' if dx<0 else 'right_overlap'
    elif y+h<308 or y>=422:
        state='depth_unresolved'
    else:
        state='between'
    return dict(state=state, edges=[l,r], patch=spot, dx_px=round(dx,2),
                rectified_px=feature(spot["center"],[l,r]))


@dataclass
class Observation:
    stage: str
    frame: int
    age_s: float
    age_limit_s: float
    measured_tip: np.ndarray
    goal: np.ndarray
    opening_m: float
    width_m: float
    wrist: dict
    head_consistent: bool
    path_verified: bool
    contact: bool=False
    lifted: bool=False
    placed: bool=False
    released: bool=False
    pose_id: str=""
    gripper: dict=None
    object_in_grasp: bool=False


def held_contact(command):
    """Use only the vendor's contact decision. A position endpoint is not contact."""
    return bool(command and command.get('mode')=='contact' and
                command.get('phase')=='contact' and command.get('held') is True and
                'aborted' in command and not command['aborted'])


class Supervisor:
    """One decision per fresh observation. Never send commands from this module."""
    def __init__(self):
        self.frame = -1
        self.stage = 'edge'
        self.previous = None

    def decide(self, o):
        if self.stage in ('done','replan') or o.stage != self.stage:
            return 'reject_phase'
        if (o.frame<=self.frame or not 0<=o.age_s<o.age_limit_s or not o.path_verified
                or not np.isfinite([o.measured_tip,o.goal]).all()):
            self.stage='replan'
            return 'reject_feedback'
        self.frame=o.frame
        error = o.measured_tip-o.goal
        room = (o.opening_m-o.width_m)/2
        def advance(stage,action):
            self.stage=stage
            return action
        if self.stage in ('edge','approach'):
            if not o.head_consistent:
                return advance('replan','refresh_scene')
            if not np.isfinite(room) or room<=0:
                return advance('replan','insufficient_opening')
            dx=float(error[0])
            crossed=self.previous is not None and self.previous*dx<=0
            self.previous=dx
            if crossed or abs(dx)<=room or dx<0:
                return advance('center','end_sweep')
            if o.wrist.get('state')=='between':
                return advance('center','review_near')
            return advance('approach','next_checked_segment')
        if self.stage in ('center','descend'):
            if not o.head_consistent:
                return advance('replan','refresh_scene')
            if not np.isfinite(room) or room<=0:
                return advance('replan','insufficient_opening')
            if o.wrist.get('state')!='between':
                return advance('replan','reobserve_above')
            # Never treat mere image overlap as proof of lateral alignment.
            offset = o.wrist.get('dx_px',float('nan'))
            if not np.isfinite(offset):
                return advance('replan','missing_visual_error')
            if not (o.wrist.get('calibrated') and o.wrist.get('centered')):
                return advance('replan','need_calibrated_correction')
            if np.linalg.norm(error[:2])>room:
                return advance('replan','recenter_in_plane')
            if not o.wrist.get('depth_verified'):
                return advance('replan','verify_height')
            if self.stage=='center' and error[2]>0:
                return advance('descend','verified_descent')
            if self.stage=='descend' and error[2]>room:
                return 'continue_descent'
            if self.stage=='descend' and abs(error[2])<=room:
                return advance('contact','verify_contact')
            return advance('replan','verify_height')
        held=held_contact(o.gripper)
        if self.stage=='contact' and held and o.object_in_grasp:
            return advance('lift','verify_lift')
        if self.stage=='lift' and held and o.lifted:
            return advance('replace','verify_replace')
        if self.stage=='replace' and o.placed and held:
            return advance('release','verify_release')
        opened=(o.gripper and o.gripper.get('mode')=='position' and
                o.gripper.get('phase')=='done' and o.gripper.get('held') is False and
                'aborted' in o.gripper and not o.gripper['aborted'] and
                np.isfinite(room) and room>0)
        if self.stage=='release' and o.released and opened and not o.contact:
            return advance('retreat','recheck_return')
        if self.stage=='retreat' and o.released and opened and not o.contact:
            return advance('done','end')
        return advance('replan','missing_grasp_evidence')


def local_correction(view, pixel_per_m, room, max_step, *, residual_bound):
    """Use only a validated local 2x2 Jacobian for this pose and height.
    Input is error relative to a calibrated grasp reference. Output is an
    in-plane displacement proposal for new IK and collision checks.
    """
    J = np.asarray(pixel_per_m,float)
    e = np.asarray(view,float)
    if (J.shape!=(2,2) or e.shape!=(2,) or not np.isfinite(J).all() or
            not np.isfinite(e).all() or not np.isfinite([room,max_step,residual_bound]).all()
            or not 0<=residual_bound<room or max_step<=0 or np.linalg.matrix_rank(J)<2):
        raise ValueError('No reliable local calibration or usable opening')
    shift = -np.linalg.solve(J,e)
    norm = np.linalg.norm(shift)
    return dict(centered=bool(norm+residual_bound<=room),
                delta_m=(shift*min(1.,max_step/norm) if norm else shift).tolist(),
                execution_allowed=False)


def head_evidence(image, reference, current):
    """Explain a centroid shift without inferring scene stability or contact."""
    if not reference or not current:
        return None
    x,y,w,h = reference['box']
    roi = image[y:y+h,x:x+w]
    hue,sat,val = cv2.split(cv2.cvtColor(roi,cv2.COLOR_BGR2HSV))
    red = ((hue<=9)|(hue>=170)) & (sat>120) & (val>65)
    stem_shift=None
    if 'stem' in reference and 'stem' in current:
        stem_shift=float(np.linalg.norm(np.subtract(current['stem'],reference['stem'])))
    return dict(shift_px=float(np.linalg.norm(np.subtract(current['center'],reference['center']))),
                stem_shift_px=stem_shift,
                box_change_px=np.subtract(current['box'],reference['box']).tolist(),
                red_pixels_in_reference_box=int(red.sum()))


def camera_decision(supervisor, observation, frames, counters, age_ms, reference_head,
                    head_tolerance_px, calibration=None):
    """Fuse a paired snapshot with feedback taken at this planning boundary.
    Use the oldest observation. Never count a reused frame as independent.
    A local calibration must refer to the same tool angle, opening and depth.
    """
    from dataclasses import replace
    view = jaw_view(frames['hand_b'])
    cone = yellow(frames['head'])
    evidence=head_evidence(frames['head'],reference_head,cone)
    head_ok=bool(evidence and evidence['shift_px']<=head_tolerance_px)
    # A gripper crossing the box can bias the centroid. Require both the
    # stem and outline to agree. Never infer wrist alignment from this.
    if evidence and evidence['stem_shift_px'] is not None:
        stem_ok=evidence['stem_shift_px']<=head_tolerance_px
        outline_ok=max(map(abs,evidence['box_change_px']))<=head_tolerance_px
        head_ok=stem_ok and (head_ok or (outline_ok and
                 evidence['red_pixels_in_reference_box']>0 and view['state']=='between'))
    correction = None
    if observation.stage in ('center','descend') and view['state']=='between' and calibration is not None:
        # Both feature coordinates are relative to the live finger aperture.
        xy = [view['dx_px'], view['patch']['center'][1]]
        if calibration.get('coordinates')=='rectified_wrist_B':
            if not observation.pose_id or observation.pose_id!=calibration.get('pose_id'):
                supervisor.stage='replan'
                return dict(action='calibration_pose_mismatch',execution_allowed=False)
            xy=view['rectified_px']
        correction = local_correction(np.subtract(xy,calibration['reference_px']),
                                      calibration['pixel_per_m'],
                                      (observation.opening_m-observation.width_m)/2,
                                      calibration['max_step_m'],
                                      residual_bound=calibration['residual_m'])
        view.update(calibrated=True, centered=correction['centered'],
                    depth_verified=observation.wrist.get('depth_verified',False))
    pair = ('head','hand_b')
    old = getattr(supervisor,'seen',{})
    if any(counters[k]<=old.get(k,-1) for k in pair):
        supervisor.stage='replan'
        return dict(action='reject_feedback',execution_allowed=False)
    supervisor.seen={k:counters[k] for k in pair}
    ages = [observation.age_s]+[age_ms[k]/1000 for k in pair]
    age = max(ages) if np.isfinite(ages).all() and min(ages)>=0 else float('inf')
    data=replace(observation,age_s=age,wrist=view,head_consistent=head_ok)
    action=supervisor.decide(data)
    return dict(action=action,head_ok=head_ok,wrist=view,
                head_evidence=evidence,
                correction=correction if action=='need_calibrated_correction' else None,
                execution_allowed=False)


def preview_sweep(arm, measured, next_q, goal_x, room):
    """Inspect a proposed short line before issuance. Left-side approach only.
    Crossing between samples must also hand off to local alignment.
    """
    x = np.array([arm.fk(q)[-1,0,3]-goal_x for q in np.linspace(measured,next_q,65)])
    if not np.isfinite(x).all() or not np.isfinite(room) or room<=0:
        raise ValueError('Invalid sweep geometry')
    hits = np.flatnonzero(x<=room)
    return None if not len(hits) else float(hits[0]/64)


def review_boundary(supervisor, observation, arm, measured, destination, gravity,
                    reference_head, head_tolerance_px, calibration=None, *, snapshot=None):
    """Read-only gate before the next approach step. Caller must verify a
    shortened or corrected path again. Does not interrupt a running Move plan.
    """
    from dataclasses import replace
    from short_moves import next_goal
    q = np.asarray(measured,float)
    started = time.monotonic()
    if snapshot is None:
        snapshot = read_pair(getattr(supervisor,'seen',None))
    frames,counters,age_ms = snapshot
    updated = replace(observation, measured_tip=arm.fk(q)[-1,:3,3],
                      age_s=observation.age_s+max(age_ms.values())/1000)
    out=camera_decision(supervisor,updated,frames,counters,age_ms,reference_head,
                        head_tolerance_px,calibration)
    if out['action']=='next_checked_segment':
        tentative,_=next_goal(q,destination)
        f=preview_sweep(arm,q,tentative,observation.goal[0],
                        (observation.opening_m-observation.width_m)/2)
        if f is not None:
            out.update(action='shorten_and_recheck',fraction=f)
        points=np.linspace(q,tentative,65)
        out['predicted_static_Nm']=float(max(np.max(abs(gravity(v,observation.opening_m/2)))
                                            for v in points))
    if updated.age_s + time.monotonic()-started >= updated.age_limit_s:
        supervisor.stage='replan'
        return dict(action='reject_feedback',execution_allowed=False)
    return out
