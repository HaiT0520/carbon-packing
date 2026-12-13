"""Three-view, stop-and-look planning. No device ownership, motor I/O or grip permit."""
import cv2
import numpy as np
from scipy.optimize import least_squares
from visual_feedback import read_views,yellow
from wrist_local import K,DISTORTION

CAMERAS={'right':'hand_a','left':'hand_b'}


def roles(tips,goal,feasible):
    """Filter by verified task feasibility before comparing measured tip distances."""
    if set(tips)!=set(CAMERAS) or np.shape(goal)!=(3,) or not np.isfinite(goal).all():
        raise ValueError('Expected two tip poses and one finite goal')
    dist={}
    for k,p in tips.items():
        if np.shape(p)!=(3,) or not np.isfinite(p).all():
            raise ValueError('Invalid tip')
        dist[k]=float(np.linalg.norm(np.subtract(p,goal)))
    eligible=[k for k in tips if feasible.get(k) is True]
    active=min(eligible,key=dist.get) if eligible else None
    return dict(distance_m=dist,primary=active,observer=next((k for k in tips if k!=active),None)
                if active else None,execution_allowed=False)


def project_wrist(arm,q,xyz):
    """CAD wrist mount, shared nominal lens intrinsics. Raw images stay unflipped."""
    cam=arm.fk(q)[6]@arm.camera
    points=(np.asarray(xyz,float).reshape(-1,3)-cam[:3,3])@cam[:3,:3]
    if not np.isfinite(points).all() or np.any(points[:,2]<=0):
        raise ValueError('Point behind observer')
    uv=cv2.projectPoints(points,np.zeros(3),np.zeros(3),K,DISTORTION)[0]
    return uv.reshape(-1,2)


def follow(arm,q,goal,focus,spot,bounds):
    """Suggest a small wrist-only adjustment with the primary stationary.
    Anchor the projected track to the observed pepper. Verify all joints and
    the movement corridor before any use. No wrist pixels become robot range.
    """
    q=np.array(q,float)
    if spot is None or q.shape!=(7,):return None
    pts=np.array([goal,focus])
    uv=project_wrist(arm,q,pts)
    bias=np.subtract(spot['center'],uv[0])
    old=uv+bias
    # Keep the target and approaching hand above the observer's own fingers.
    ref=np.array([320.,190.])
    limit=np.radians(4)
    lo=np.maximum(-limit,bounds[0,-3:]-q[-3:])
    hi=np.minimum(limit,bounds[1,-3:]-q[-3:])
    if np.any(lo>=hi) or np.any(lo>0) or np.any(hi<0):return None
    def residual(dx):
        xy=project_wrist(arm,np.r_[q[:4],q[4:]+dx],pts)+bias
        return np.r_[(xy.mean(0)-ref)/100,dx*3]
    # Minimize motions when the current view already covers the whole region.
    if np.all((old>=[95,65])&(old<=[545,260])):return None
    result=least_squares(residual,np.zeros(3),bounds=(lo,hi))
    if not result.success or np.linalg.norm(residual(result.x))>=np.linalg.norm(residual(np.zeros(3))):
        return None
    return np.r_[q[:4],q[4:]+result.x]


def red_mask(image):
    h,s,v=cv2.split(cv2.cvtColor(image,cv2.COLOR_BGR2HSV))
    return ((h<10)|(h>169))&(s>105)&(v>65)


def side_evidence(image,baseline=None):
    """Suppress the observer's fingers and stationary red objects using a reference."""
    spot=yellow(image,True)
    out=dict(pepper=spot,red_candidates=[],execution_allowed=False)
    if baseline is None:return out
    # Estimate only an image-plane shift. No metric claims from red blobs.
    old=yellow(baseline,True)
    if not spot or not old:return out
    dx,dy=np.subtract(spot['center'],old['center'])
    original=red_mask(baseline).astype('uint8')
    stable=cv2.warpAffine(original,np.float32([[1,0,dx],[0,1,dy]]),(640,480))
    new=red_mask(image)&(cv2.dilate(stable|original,np.ones((9,9),np.uint8))==0)
    new[308:]=False
    m=cv2.morphologyEx(new.astype('uint8'),cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    _,_,boxes,centres=cv2.connectedComponentsWithStats(m)
    for box,center in zip(boxes[1:],centres[1:]):
        if box[4]>=80:
            out['red_candidates'].append(dict(box=box.tolist(),center=center.tolist(),
                    offset_px=(center-spot['center']).round(2).tolist()))
    return out


def trio(last=None):
    return read_views(('head','hand_a','hand_b'),last)


def check_trio(frames, counters, ages_ms, previous, max_age_s, primary,
               observer_reference, reference_head, head_tolerance_px=6):
    """One stationary checkpoint. Ignore stale sets and invalid side references.

    It is the caller's responsibility to capture a new empty reference after
    re-aiming the observing wrist. The two wrists have different extrinsics.
    """
    from visual_feedback import head_evidence
    if primary not in CAMERAS:
        raise ValueError('Unknown active side')
    observer=next(k for k in CAMERAS if k!=primary)
    out=dict(primary=primary,observer=observer,execution_allowed=False)
    for key in ('head','hand_a','hand_b'):
        age=ages_ms.get(key)
        if (key not in frames or getattr(frames[key],'shape',None)!=(480,640,3)
                or counters.get(key,-1)<=previous.get(key,-1)
                or age is None or not np.isfinite(age) or not 0<=age<1000*max_age_s):
            return dict(out,action='reacquire',camera=key)
    head=yellow(frames['head'])
    e=head_evidence(frames['head'],reference_head,head)
    side=side_evidence(frames[CAMERAS[observer]],observer_reference)
    wrist=yellow(frames[CAMERAS[primary]],True)
    out.update(head=e,side=side,primary_patch=wrist)
    # Center shifts under foreground occlusion are not a license to close.
    if (not e or e['shift_px']>head_tolerance_px or
            (e['stem_shift_px'] is not None and e['stem_shift_px']>head_tolerance_px)):
        return dict(out,action='review_head')
    if side['pepper'] is None:
        return dict(out,action='observer_target_missing')
    if observer_reference is None or yellow(observer_reference,True) is None:
        return dict(out,action='need_side_reference')
    if not side['red_candidates']:
        return dict(out,action='primary_not_located')
    if wrist is None:
        return dict(out,action='review_primary')
    return dict(out,action='compare_depth')


def intersect_rays(origins, directions):
    """Offline fit of corresponding calibrated 3-D rays in a common frame.

    Each observation must refer to the same physical feature. A visible
    silhouette centroid and a stem are not corresponding points.
    """
    o=np.asarray(origins,float)
    rays=np.asarray(directions,float)
    if (o.ndim!=2 or o.shape[1]!=3 or o.shape!=rays.shape or len(o)<2 or
            not np.isfinite([o,rays]).all() or not np.ptp(o,axis=0).any()):
        raise ValueError('Expected independent camera centers and finite rays')
    norms=np.linalg.norm(rays,axis=1,keepdims=True)
    if np.any(norms==0):raise ValueError('Invalid direction')
    rays=rays/norms
    planes=np.eye(3)-rays[:,:,None]*rays[:,None,:]
    A=planes.sum(axis=0)
    if np.linalg.matrix_rank(A)<3:raise ValueError('No parallax')
    pt=np.linalg.solve(A,np.einsum('nij,nj->i',planes,o))
    delta=pt-o
    if np.any(np.einsum('ij,ij->i',rays,delta)<=0):
        raise ValueError('Point behind camera')
    error=np.linalg.norm(np.cross(delta,rays),axis=1)
    return dict(point_m=pt.tolist(),max_ray_distance_m=float(max(error)),
                condition_number=float(np.linalg.cond(A)),execution_allowed=False)
