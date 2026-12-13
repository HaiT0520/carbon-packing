"""Offline effort-aware waypoints for the Prime Lite arms. No robot I/O."""
from pathlib import Path
import numpy as np
import pinocchio as pin
from scipy.optimize import minimize
import yaml

CAL = Path.home()/'Projects/lite_hackthon_repo/lite_ws/src/lite_motor_controller/lite_controller/config/gravity'


class Gravity:
    """Independent static estimate. No friction, acceleration or object mass included."""
    def __init__(self, names, measured):
        self.model = m = pin.buildModelFromUrdf(str(CAL/'lite_arm_model.urdf'))
        params = yaml.safe_load((CAL/'inertia_params.yaml').read_text())['links']
        self.names = list(m.names)[1:]
        self.active = [self.names.index(n) for n in names]
        side=names[0].split('_')[0]
        if side not in ('left','right') or any(not n.startswith(side+'_') for n in names):
            raise ValueError('Expected one arm')
        self.q = np.array([measured[n.removesuffix('_passive_joint')] for n in self.names], float)
        self.fingers = [self.names.index(n) for n in (side+'_gripper',side+'_gripper_passive_joint')]
        if len(names) != 7 or len(self.names) != m.nq or not np.isfinite(self.q).all():
            raise ValueError('Unexpected model or feedback')
        for i, n in enumerate(self.names, 1):
            row = params[n]
            # A null mass is unidentifiable in the static model. Retain the
            # model mass and replace the first moment as a pair.
            mass = row['mass'] if row['mass'] is not None else m.inertias[i].mass
            if mass <= 0:
                raise ValueError(n)
            m.inertias[i] = pin.Inertia(mass, np.array(row['first_moment'])/mass, np.eye(3))
        self.data = m.createData()

    def __call__(self, q, opening=.047):
        self.q[self.active] = q
        self.q[self.fingers] = opening
        return pin.computeGeneralizedGravity(self.model, self.data, self.q)[self.active]


def solve(arm, gravity, point, seed, bounds, *, rotation=None, weight=1., midpoint=False):
    """Horizontal closing axis. Optionally preserve grasp orientation for lift."""
    def constraints(q):
        tip = arm.fk(q)[-1]
        if rotation is None:
            return np.r_[tip[:3,3]-point, tip[2,0]]
        delta = rotation.T @ tip[:3,:3]
        return np.r_[tip[:3,3]-point, delta[0,2], delta[1,2], delta[1,0]]

    def posture(q):
        frames = arm.fk(q)
        return [.79-frames[3,2,3], (1 if arm.side=='left' else -1)*frames[3,0,3]-.08, -frames[-1,2,2], frames[-1,0,0]]

    def cost(q):
        if midpoint:
            return np.sum((q-seed)**2)
        tip = arm.fk(q)[-1]
        effort = gravity(q)
        return (weight*(effort[0]**2 + .15*effort[1:]@effort[1:]) +
                1.5*tip[2,2] - .55*tip[0,0] + .22*np.sum((q-seed)**2) +
                .25*np.sum(q[5:]**2))

    result = minimize(cost, np.clip(seed,*bounds), method='SLSQP', bounds=bounds.T,
                      constraints=[dict(type='eq',fun=constraints),dict(type='ineq',fun=posture)],
                      options=dict(ftol=1e-9,maxiter=90))
    q = result.x
    if not result.success or np.max(abs(constraints(q))) > 1e-6 or min(posture(q)) < -1e-6:
        raise ValueError('No pose for this approach')
    if rotation is not None and np.trace(rotation.T@arm.fk(q)[-1,:3,:3]) < 2.999:
        raise ValueError('Orientation branch changed')
    return q


def assess(arm, gravity, route, goal, spacing=.5):
    """Measure whole lines in joint space, not just the endpoint cost."""
    worst, lateral, forward, backtrack = 0., 0., 0., 0.
    prev = None
    for a,b in zip(route,route[1:]):
        count = max(2, int(np.ceil(np.degrees(abs(a-b).max())/spacing)))
        for q in np.linspace(a,b,count+1):
            tip = arm.fk(q)[-1,:3,3]
            worst = max(worst, float(np.max(abs(gravity(q)))))
            lateral = max(lateral,goal[0]-tip[0])
            forward = max(forward,goal[1]-tip[1])
            if prev is not None:
                backtrack += max(0.,tip[0]-prev)
            prev = tip[0]
    return dict(peak_static_Nm=round(worst,3), cross_mm=round(lateral*1000,1),
                beyond_mm=round(forward*1000,1), lateral_return_mm=round(backtrack*1000,1))
