"""Compare offline elbow-fold strategies, including mesh contact checks. No hardware commands."""
import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import coal
import numpy as np
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation

from elbow import Arm, CONFIG, MODEL, MESHES, measure, sweep, transform, vec


def collision_pose(t):
    return coal.Transform3s(t[:3, :3], t[:3, 3])


class MeshCheck:
    """One moving arm, non-neighbours, fixed torso and the tabletop."""
    def __init__(self, arm, snapshot):
        robot = ET.parse(MODEL).getroot()
        joints = {j.get('name'): j for j in robot.findall('joint')}
        loader = coal.MeshLoader()

        def visual(name):
            item = robot.find(f'link[@name="{name}"]/visual')
            mesh = MESHES / item.find('geometry/mesh').get('filename').split('/')[-1]
            return loader.load(str(mesh)), transform(item)

        self.parts = []
        finger = json.loads(snapshot.read_text())['joints'][arm.side+'_gripper']['position']
        for i, name, _ in arm.parts:
            j = joints[name]
            mesh, t = visual(j.find('child').get('link'))
            if name not in arm.names:
                origin = transform(j)
                if j.get('type') == 'prismatic':
                    origin[:3, 3] += origin[:3, :3] @ vec(j.find('axis'), 'xyz') * finger
                t = origin @ t
            self.parts.append((i, mesh, t, name))
        mesh, t = visual('world_root')
        self.body = mesh, collision_pose(t)
        self.request = coal.CollisionRequest()

    def hit(self, p, q):
        return coal.collide(*p, *q, self.request, coal.CollisionResult()) > 0

    def check(self, frames, scene):
        top = CONFIG['nominal_camera_height_m'] - scene['table_drop_m']
        edge = CONFIG['nominal_camera_forward_m'] + scene['near_inferred_m']
        depth = CONFIG['depth_m']
        rotation = Rotation.from_euler('z', -np.arctan(scene['slope'])).as_matrix()
        # Extend sideways to avoid assuming table centering. 4 cm is a proxy
        # for the tabletop thickness, supports underneath are not modelled.
        center = np.array([0, -edge, top-.02]) + rotation @ np.array([0, -depth/2, 0])
        table = coal.Box(2*CONFIG['width_m'], depth, .04), coal.Transform3s(rotation, center)
        hits = set()
        for f in frames:
            objs = [(c, collision_pose(f[i] @ t)) for i, c, t, _ in self.parts]
            for k, obj in enumerate(objs):
                i, _, _, name = self.parts[k]
                if self.hit(obj, table):
                    hits.add((name, 'table'))
                if i > 0 and self.hit(obj, self.body):
                    hits.add((name, 'body'))
                for j, other in enumerate(objs[:k]):
                    if i-self.parts[j][0] > 1 and self.hit(obj, other):
                        hits.add((name, self.parts[j][3]))
        return sorted(hits)


def tilt_search(arm, scene):
    target = scene['yellow_visible_surface']
    if not target or target['rgb_clipped']:
        return None
    # Approximate target, not a calibrated base-to-camera transformation.
    point = np.array([target['left_m'], -target['forward_m']-CONFIG['nominal_camera_forward_m'],
                      CONFIG['nominal_camera_height_m']-scene['table_drop_m']+target['above_table_m']+.04])

    def score(q):
        return arm.fk(q)[-1, 2, 2] + 1e-6*np.linalg.norm(q-arm.start)**2

    def low_elbow(q):
        e = arm.fk(q)[3, :3, 3]
        return [.79-e[2], e[0]-.08]

    cons = [dict(type='eq', fun=lambda q: arm.fk(q)[-1, :3, 3]-point),
            dict(type='ineq', fun=low_elbow)]
    choices = []
    rng = np.random.default_rng(54)
    for seed in [arm.start, *rng.uniform(*arm.bounds, (20, 7))]:
        res = minimize(score, seed, bounds=arm.bounds.T, constraints=cons, method='SLSQP',
                       options=dict(ftol=1e-8, maxiter=80))
        if res.success:
            choices.append(res)
    result = dict(nominal_point_mm=(point*1000).round(1).tolist(), converged=len(choices))
    if choices:
        q = min(choices, key=lambda r: r.fun).x
        result['best_tilt_degrees'] = round(np.degrees(np.arccos(np.clip(-arm.fk(q)[-1, 2, 2], -1, 1))), 1)
        result['at_limit'] = [name for name, limits, x in zip(arm.names, arm.bounds.T, q)
                              if np.min(abs(limits-x)) < 1e-4]
    return result


def compare(folder, snapshot, samples=100):
    scene = measure(folder)
    arm = Arm(snapshot)
    checker = MeshCheck(arm, snapshot)
    # Offline hypotheses in model coordinates. The same final posture for
    # the last two isolates the effect of tucking before reaching forward.
    goal = [30, -85, 20, -120, 0, 39, 0]
    paths = dict(bend_only=[[0, -87, 0, -90, 0, 0, 0]],
                 simultaneous=[goal], tuck_first=[[30, -85, 20, -83, 0, 39, 0], goal])
    # Round the intermediate corner by a quadratic Bezier in joint space.
    # Only compare geometry here. No time profile or command stream.
    middle = np.array(paths['tuck_first'][0], dtype=float)
    enter = middle + .25*(np.degrees(arm.start)-middle)
    leave = middle + .25*(np.array(goal)-middle)
    arc = [(1-t)**2*enter + 2*(1-t)*t*middle + t*t*leave for t in np.linspace(0, 1, 13)]
    paths['rounded_tuck'] = [*arc, goal]
    results, tracks = {}, {}
    for name, path in paths.items():
        count = samples if name != 'rounded_tuck' else max(16, samples//3)
        result, tracks[name] = sweep(arm, path, scene, count)
        result['samples_per_segment'] = count
        result['mesh_contacts'] = checker.check(arm.path(path, count), scene)
        results[name] = result
    return dict(execution_allowed=False, reference=snapshot.name,
                scene=scene, approaches=results, low_elbow_hover=tilt_search(arm, scene)), tracks


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--samples', type=int, default=100)
    args = parser.parse_args()
    if args.samples < 2:
        parser.error('Need two or more samples')
    report, tracks = compare(args.folder, args.snapshot, args.samples)
    (args.folder/'review.json').write_text(json.dumps(report, indent=2))
    np.savez(args.folder/'paths.npz', **tracks)
    print(json.dumps(report, indent=2))
