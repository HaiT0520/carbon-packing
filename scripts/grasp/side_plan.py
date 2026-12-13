"""Offline only. Compare both roles for a closed, empty, high observation pass.

Inputs are saved RGB-D and joint files. No session, target stream or arm driver.
This planner deliberately reports only summary geometry, not executable actions.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from console.single_axis import Geometry
from elbow import Arm, CONFIG, apply
from effort_path import Gravity, solve
from pepper import estimate
from review import MeshCheck, collision_pose
from scene_obstacles import neighbors, pepper
from short_moves import check_hold
from side_view import CAMERAS, project_wrist, roles
from table import measure

# Independently selected tuck and viewing seeds in each arm's joint convention.
# These are solver inputs. All paths, including the return, are checked anew.
SEEDS = {
    'right': dict(tuck=[38,70,-35,90,-37,19,-4], edge=[36,74,-21,97,-18,14,10],
                  view=[39,48,-18,109,-62,27,39], mid=[9,80,4,92,-8,23,3],
                  near=[0,81,9,90,-5,17,4]),
    'left': dict(tuck=[36,-85,21,-87,0,37,0], edge=[36,-85,21,-125,0,37,0],
                 view=[36,-50,18,-105,61,36,-40], mid=[7,-80,-1,-101,13,31,0],
                 near=[1.58,-85.2,-5.63,-91.5,9.71,19.45,2.66])
}


def window(arm):
    base=np.array([[-178,-88,-88,-133,-88,-38,-43],[43,108,88,-2,88,38,43]]
                  if arm.side=='left' else
                  [[-178,-108,-88,2,-88,-38,-43],[43,88,88,133,88,38,43]])
    return np.stack([np.maximum(arm.bounds[0],np.radians(base[0])),
                     np.minimum(arm.bounds[1],np.radians(base[1]))])


def observation_pose(arm,goal,focus):
    """Fit the two features in the upper part of the image, clear of the fingers."""
    sign=1 if arm.side=='left' else -1
    seed=np.radians(SEEDS[arm.side]['view'])
    def residual(q):
        f=arm.fk(q)
        cam=f[6]@arm.camera
        line=((goal+focus)/2-cam[:3,3])@cam[:3,:3]
        return np.r_[4*(line[:2]-[0,-.13*line[2]]),min(0.,line[2]),
                     2*(cam[:3,3]-[sign*.245,-.19,.65]),
                     f[-1,:3,3]-[sign*.16,-.22,.583],.09*(q-seed)]
    fit=least_squares(residual,seed,bounds=window(arm),max_nfev=80)
    if not fit.success:
        raise ValueError('No side pose')
    return fit.x


def approach(arm,gravity,goal):
    sign=1 if arm.side=='left' else -1
    seed=SEEDS[arm.side]
    poses=[np.radians(seed[key]) for key in ('tuck','edge')]
    for name,offset in [('mid',[sign*.10,.09,.10]),('near',[sign*.064,.064,.101])]:
        poses.append(solve(arm,gravity,goal+offset,np.radians(seed[name]),window(arm),
                           weight=.2,midpoint=name=='near'))
    return poses


class PairPlan:
    def __init__(self,folder,snapshot):
        self.scene=measure(folder)
        fit=estimate(folder)
        self.top=CONFIG['nominal_camera_height_m']-self.scene['table_drop_m']
        self.edge=CONFIG['nominal_camera_forward_m']+self.scene['near_inferred_m']
        self.goal=np.array(fit['nominal_base_mm'])*[.001,-.001,.001]+[0,0,self.top]
        self.objects=neighbors(folder,self.goal,self.top)
        self.objects['pepper']=pepper(fit['best'],self.goal)
        self.geom=Geometry()
        self.home={k:float(v['position']) for k,v in json.loads(snapshot.read_text())['joints'].items()}
        self.arms={s:Arm(snapshot,s) for s in SEEDS}
        self.mesh={s:MeshCheck(a,snapshot) for s,a in self.arms.items()}
        self.load={s:Gravity(a.names,self.home) for s,a in self.arms.items()}

    def line(self,state,side,dest):
        a=self.arms[side]
        mesh=self.mesh[side]
        p=np.array([state[n] for n in a.names])
        target=dict(zip(a.names,dest))
        check_hold(self.geom,state,target,lambda:None)
        steps=max(2,int(np.ceil(np.degrees(abs(dest-p).max())/.1))+1)
        top=self.top
        low=float('inf')
        torque=0.
        frames=[]
        for q in np.linspace(p,dest,steps):
            f=a.fk(q)
            frames.append(f)
            torque=max(torque,float(abs(self.load[side](q,state[side+'_gripper'])).max()))
            for i,n,v in a.parts:
                pts=apply(f[i],v)
                gap=max((pts[:,1]+self.scene['slope']*pts[:,0]+self.edge).min(),
                        pts[:,2].min()-top)
                if gap<=0:
                    raise ValueError('Table edge '+n)
                low=min(low,float(gap))
            for i,m,t,n in mesh.parts:
                obj=m,collision_pose(f[i]@t)
                for key,other in self.objects.items():
                    if mesh.hit(obj,other):
                        raise ValueError(n+' hits '+key)
        hits=mesh.check(frames,self.scene)
        if hits:
            raise ValueError(str(hits))
        return dict(samples=steps,clearance_mm=round(low*1000,2),static_Nm=round(torque,3))

    def candidate(self,primary):
        observer='right' if primary=='left' else 'left'
        a=self.arms[primary]
        b=self.arms[observer]
        active=approach(a,lambda q:self.load[primary](q,self.home[primary+'_gripper']),self.goal)
        focus=a.fk(active[-1])[-1,:3,3]
        watch=observation_pose(b,self.goal,focus)
        view=[np.radians(SEEDS[observer]['tuck']),watch]
        uv=project_wrist(b,watch,[self.goal,a.fk(active[-2])[-1,:3,3],focus])
        if not np.all((uv>=[0,0])&(uv<[640,308])):
            raise ValueError('Observer framing outside clear image area')
        cam=b.fk(watch)[6]@b.camera
        head=np.array([0.,-CONFIG['nominal_camera_forward_m'],CONFIG['nominal_camera_height_m']])
        v,w=head-self.goal,cam[:3,3]-self.goal
        angle=np.degrees(np.arccos(np.clip(v@w/np.linalg.norm(v)/np.linalg.norm(w),-1,1)))
        state=self.home.copy()
        lines=[]
        for name,side,poses in [('observer_out',observer,view),('primary_out',primary,active),
                                ('primary_back',primary,active[-2::-1]+[a.start]),
                                ('observer_back',observer,[view[0],b.start])]:
            for i,dest in enumerate(poses):
                try:
                    metrics=self.line(state,side,dest)
                except ValueError as exc:
                    raise ValueError(f'{name} {i+1}: {exc}') from exc
                arm=self.arms[side]
                state.update(zip(arm.names,dest))
                lines.append(dict(stage=name,arm=side,**metrics))
        return dict(verified=True,observer=observer,camera=CAMERAS[observer],
                    target_mid_tip_px=uv.round(1).tolist(),angle_to_head_deg=round(float(angle),2),
                    min_clearance_mm=min(j['clearance_mm'] for j in lines),
                    peak_static_Nm=max(j['static_Nm'] for j in lines),
                    samples=sum(j['samples'] for j in lines),legs=lines)

    def report(self):
        tips={s:a.fk(a.start)[-1,:3,3] for s,a in self.arms.items()}
        checks={}
        for s in self.arms:
            try:
                checks[s]=self.candidate(s)
            except ValueError as exc:
                checks[s]=dict(verified=False,reason=str(exc))
        choice=roles(tips,self.goal,{k:v['verified'] for k,v in checks.items()})
        return dict(scope='empty high observation only',execution_allowed=False,
                    nominal_goal_mm=(self.goal*1000).round(2).tolist(),choice=choice,checks=checks)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('snapshot',type=Path)
    args=parser.parse_args()
    print(json.dumps(PairPlan(args.folder,args.snapshot).report(),indent=2,allow_nan=False))
