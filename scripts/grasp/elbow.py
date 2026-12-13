"""Offline geometry experiment. No ROS node, control interface or trajectory export."""
import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation
from table import ROOT, CONFIG, measure

MODEL = ROOT / "config/gripper/robot.urdf"
MESHES = Path.home() / "Projects/lite_hackthon_repo/lite_ws/src/lite_motor_controller/lite_description/meshes"


def vec(item, key):
    return np.fromstring(item.get(key), sep=" ")


def transform(item):
    t = np.eye(4)
    o = item.find("origin")
    if o is not None:
        t[:3, :3] = Rotation.from_euler("xyz", vec(o, "rpy")).as_matrix()
        t[:3, 3] = vec(o, "xyz")
    return t


def apply(t, points):
    return points @ t[:3, :3].T + t[:3, 3]


def vertices(robot, name):
    visual = robot.find(f'link[@name="{name}"]/visual')
    filename = visual.find("geometry/mesh").get("filename").split("/")[-1]
    path = MESHES / filename
    dtype = [('normal', '<3f'), ('corners', '<(3,3)f'), ('attr', '<u2')]
    data = np.fromfile(path, dtype=dtype, offset=84)
    v = data['corners'].reshape(-1, 3).astype(float)
    # The mesh origin can differ substantially from the link origin.
    return apply(transform(visual), v[ConvexHull(v).vertices])


class Arm:
    def __init__(self, snapshot, side='left'):
        if side not in ('left','right'):
            raise ValueError('Unknown arm')
        self.side=side
        robot = ET.parse(MODEL).getroot()
        js = {j.get("name"): j for j in robot.findall("joint")}
        self.names = [k for k, j in js.items() if k.startswith(side+'_') and j.get('type') == 'revolute']
        joints = [js[k] for k in self.names]
        state = json.loads(snapshot.read_text())["joints"]
        self.start = np.array([state[k]['position'] for k in self.names])
        self.axes = np.array([vec(j.find("axis"), "xyz") for j in joints])
        self.bounds = np.array([[float(j.find("limit").get(k)) for j in joints] for k in ["lower", "upper"]])
        self.local = np.stack([transform(j) for j in joints + [js[side+'_gripper_tip_middle_joint']]])
        self.parts = []
        for i, joint in enumerate(joints):
            self.parts.append((i, self.names[i], vertices(robot, joint.find('child').get('link'))))
        self.camera=transform(js[side+'_wrist_camera_joint'])
        for key in [side+'_wrist_camera_joint', side+'_gripper', side+'_gripper_passive_joint']:
            j = js[key]
            t = transform(j)
            if j.get('type') == 'prismatic':
                t[:3, 3] += t[:3, :3] @ vec(j.find("axis"), "xyz") * state[side+'_gripper']['position']
            self.parts.append((6, key, apply(t, vertices(robot, j.find('child').get('link')))))

    def fk(self, q):
        frames = self.local.copy()
        frames[:7, :3, :3] = frames[:7, :3, :3] @ Rotation.from_rotvec(self.axes*q[:, None]).as_matrix()
        for i in range(1, 8):
            frames[i] = frames[i-1] @ frames[i]
        return frames

    def path(self, poses, n=100):
        start = self.start
        for degrees in poses:
            goal = np.radians(degrees)
            for q in np.linspace(start, goal, n+1):
                if not ((self.bounds[0] <= q).all() and (q <= self.bounds[1]).all()):
                    raise ValueError("Joint limit exceeded")
                yield self.fk(q)
            start = goal


def sweep(arm, poses, scene, n=100):
    z = CONFIG['nominal_camera_height_m'] - scene['table_drop_m']
    edge = CONFIG['nominal_camera_forward_m'] + scene['near_inferred_m']
    slope = scene['slope']
    tracks, margin, rear, lateral, culprit = [], np.inf, 0, 0, ''
    for f in arm.path(poses, n):
        low = np.inf
        for i, name, v in arm.parts:
            w = apply(f[i], v)
            rear = max(rear, w[:, 1].max())
            lateral = max(lateral, w[:, 0].max())
            low = min(low, w[:, 2].min())
            # Conservatively require the whole part to be behind the near
            # edge or entirely above the surface at each sampled pose.
            clearance = max((w[:, 1]+slope*w[:, 0]+edge).min(), w[:, 2].min()-z)
            if clearance < margin:
                margin, culprit = clearance, name
        tracks.append([*f[3, :3, 3], *f[-1, :3, 3], low])
    return dict(clearance_bound_mm=round(margin*1000, 1), critical_part=culprit,
                rear_mm=round(rear*1000, 1), lateral_mm=round(lateral*1000, 1),
                end_low_above_table_mm=round((low-z)*1000, 1),
                elbow_back_mm=round((tracks[-1][1]-tracks[0][1])*1000, 1),
                end_tip_forward_mm=round(-tracks[-1][4]*1000, 1),
                end_tip_tilt_deg=round(np.degrees(np.arccos(np.clip(-f[-1, 2, 2], -1, 1))), 1)), np.array(tracks)
