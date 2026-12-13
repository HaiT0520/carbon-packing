"""Plan and check the table approach OFFLINE. No launch or command output."""
import argparse
import json
from pathlib import Path
import numpy as np
from elbow import Arm, CONFIG
from segment import Segment
from scene_obstacles import neighbors, pepper, collision_pose
from effort_path import Gravity, solve, assess
from short_moves import next_goal, timing
from pepper import estimate
from table import measure


def candidates(arm, gravity, goal, edge):
    # Search inside the pre-expansion range. Do not change any URDF limit.
    window = np.radians([[-178,-88,-88,-133,-88,-38,-43],[43,108,88,-2,88,38,43]])
    bounds = np.stack([np.maximum(window[0],arm.bounds[0]),np.minimum(window[1],arm.bounds[1])])
    opts = []
    for weight in (.05,.1,.2,.35,.5,1.):
        try:
            seed = np.radians([-45,-86,-46,-28,54,22,0])
            pick = solve(arm,gravity,goal,seed,bounds,weight=weight)
            rotation = arm.fk(pick)[-1,:3,:3]
            lift = solve(arm,gravity,goal+[0,0,.015],pick,bounds,rotation=rotation,weight=.05)
            pre = solve(arm,gravity,goal+[0,0,.055],lift,bounds,rotation=rotation,weight=.05)
            observe = solve(arm,gravity,goal+[.02,.045,.095],pre,bounds,weight=weight)
            mid = solve(arm,gravity,goal+[.10,.09,.10],(edge+observe)*.5,bounds,weight=.2)
        except ValueError:
            continue
        # A straight line in joint space can arc across the fruit. Fit
        # Cartesian midpoints before subdividing for the vendor speed caps.
        try:
            approach = solve(arm,gravity,goal+[.010,.0225,.075],(observe+pre)/2,
                             bounds,midpoint=True,rotation=arm.fk((observe+pre)/2)[-1,:3,:3])
            lower = solve(arm,gravity,goal+[0,0,.035],(pre+lift)/2,
                          bounds,midpoint=True,rotation=rotation)
            half = solve(arm,gravity,goal+[0,0,.0075],(lift+pick)/2,
                         bounds,midpoint=True,rotation=rotation)
        except ValueError:
            continue
        path = [edge,mid,observe,approach,pre,lower,lift,half,pick]
        stats = assess(arm,gravity,path,goal)
        # Prefer less gravity load and lateral overshoot, then a more upright grasp.
        tilt = np.arccos(np.clip(-rotation[2,2],-1,1))
        stats['tilt_deg'] = round(float(np.degrees(tilt)),1)
        score = stats['peak_static_Nm'] + .035*stats['cross_mm'] + .3*tilt
        opts.append((score,stats,path))
    return sorted(opts,key=lambda row:row[0])


def verify(arm, seg, measured, obstacles, path, width, gap):
    """Validate the approach from a given edge pose and the reverse geometry.
    The close/lift check models contact with the two fingers only.
    """
    samples, clear, speed = 0, [], []
    finger_names = {'left_gripper','left_gripper_passive_joint'}
    start_state = measured.copy()
    previous = path[0]
    if width>=gap:
        raise ValueError('Insufficient opening for estimated body')
    # A virtual 15 mm lift and replacement, followed by the same open return.
    reach = [(q,False) for q in path[1:]]
    carry = [(q,True) for q in (path[-2],path[-3],path[-2],path[-1])]
    legs = reach + carry
    legs += [(q,False) for q in path[-2::-1]]
    contact_pose = arm.fk(path[-1])[-1]
    body = obstacles['pepper']
    def check_scene(q, held):
        f = arm.fk(q)
        scene = obstacles
        if held:
            T = f[-1] @ np.linalg.inv(contact_pose)
            moved = (body[0],collision_pose(T))
            if any(seg.mesh.hit(moved,o) for k,o in obstacles.items() if k!='pepper'):
                raise ValueError('Carried object intersects neighbor')
            scene = obstacles | {'pepper':moved}
        for i,mesh,t,n in seg.mesh.parts:
            for k,ob in scene.items():
                if k=='pepper' and held and n in finger_names:
                    continue
                if seg.mesh.hit((mesh,collision_pose(f[i]@t)),ob):
                    raise ValueError('Collision '+n+' / '+k)

    for index,(destination,held) in enumerate(legs):
        near = 2 <= index < len(legs)-2
        p = previous
        start_state['left_gripper'] = (width if held else gap)/2
        start_state.update(zip(arm.names,map(float,p)))
        if index in (len(reach),len(reach)+len(carry)):
            for opening in np.linspace(width/2,gap/2,20):
                state = start_state | {'left_gripper':float(opening)}
                seg.geom.check(state,'left_gripper',float(opening),lambda:None)
                seg._update_opening(opening)
                check_scene(p,True)
        result = seg.verify(start_state,dict(zip(arm.names,destination)))
        clear.append(result['geometry']['clearance_bound_mm'])
        for q in np.linspace(p,destination,result['samples']):
            samples += 1
            check_scene(q,held)
        while True:
            q,done = next_goal(p,destination,near)
            scale,duration = timing(dict(zip(arm.names,p)),dict(zip(arm.names,q)),.5,near,visual=True)
            speed.append((round(float(np.degrees(abs(q-p).max())),2),round(scale*.5*180/np.pi,2)))
            if done:
                break
            p=q
        previous=destination
    return dict(checked_samples=samples, min_table_mm=min(clear), lines=len(legs),
                max_segment_deg=max(x[0] for x in speed), speed_caps_deg_s=sorted(set(x[1] for x in speed)))


def plan(folder,snapshot,binary,edge,gap):
    scene = measure(folder)
    fit = estimate(folder)
    goal = np.array(fit['nominal_base_mm'])*[.001,-.001,.001]
    top = CONFIG['nominal_camera_height_m']-scene['table_drop_m']
    goal[2] += top
    arm = Arm(snapshot)
    seg = Segment(snapshot,scene,binary)
    state = {k:v['position'] for k,v in seg.initial.items()}
    gravity = Gravity(arm.names,state)
    obstacles = neighbors(folder,goal,top)
    obstacles['pepper'] = pepper(fit['best'],goal)
    width = max(fit['best']['maximum_span_mm'])/1000
    options = candidates(arm,gravity,goal,edge)
    result = dict(execution_allowed=False, start='post_edge', observed_gap_mm=gap*1000,
                  nominal_goal_mm=(goal*1000).round(2).tolist(), candidates=[s for _,s,_ in options],
                  rejected=[], selected=None)
    if not 0<gap<=.094 or not np.isfinite(edge).all():
        raise ValueError('Invalid opening or edge posture')
    for _,stats,path in options:
        try:
            checks=verify(arm,seg,state,obstacles,path,width,gap)
        except ValueError as exc:
            result['rejected'].append(str(exc))
            continue
        result['selected']=stats | checks
        break
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,help='Registered RGB-D capture')
    parser.add_argument('snapshot',type=Path,help='Measured edge joint snapshot')
    parser.add_argument('retime',type=Path,help='Local retime.cpp build')
    args=parser.parse_args()
    arm=Arm(args.snapshot)
    gap=2*json.loads(args.snapshot.read_text())['joints']['left_gripper']['position']
    print(json.dumps(plan(args.folder,args.snapshot,args.retime,arm.start,gap),indent=2))
