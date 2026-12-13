"""Offline single-arm line checks from a full measured state, never sends a command."""
import json
import math
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
from console.single_axis import Geometry
from elbow import Arm, MODEL, sweep, transform, vec
from review import MeshCheck


def timing(binary, span):
    # Trial planning values in radians, not overrides of the hardware configuration.
    out = subprocess.run([str(binary)], input=f"{span} 0.075 0.15 0.5\n",
                         text=True, capture_output=True, check=True, timeout=2)
    return json.loads(out.stdout)


class Segment:
    def __init__(self, snapshot, scene, binary, geometry=None, *, side="left"):
        self.arm = Arm(snapshot,side)
        self.finger = side+"_gripper"
        self.mesh = MeshCheck(self.arm, snapshot)
        self.geom = geometry or Geometry()
        self.scene, self.binary = scene, Path(binary)
        self.initial = json.loads(snapshot.read_text())["joints"]
        # Preload the expensive meshes before the hardware session. Keep the
        # original transforms so that opening changes never accumulate drift.
        self._fingers = []
        robot = ET.parse(MODEL).getroot()
        for index, (link, name, vertices) in enumerate(self.arm.parts):
            if name not in (self.finger, self.finger+'_passive_joint'):
                continue
            joint = robot.find(f'joint[@name="{name}"]')
            axis = transform(joint)[:3, :3] @ vec(joint.find('axis'), 'xyz')
            mi, mesh, pose, key = self.mesh.parts[index]
            if mi != link or key != name or joint.get('type') != 'prismatic':
                raise ValueError("Unexpected finger model")
            self._fingers.append((index, link, name, vertices, mesh, pose, axis))
        if len(self._fingers) != 2:
            raise ValueError("Incomplete finger geometry")

    def _update_opening(self, opening):
        delta = opening - self.initial[self.finger]["position"]
        for index, link, name, vertices, mesh, pose, axis in self._fingers:
            shift = delta * axis
            current = pose.copy()
            current[:3, 3] += shift
            self.mesh.parts[index] = (link, mesh, current, name)
            self.arm.parts[index] = (link, name, vertices + shift)

    def verify(self, measured, goal, cancel=lambda: None):
        """A named, bounded single segment. Passive finger joints follow measured opening."""
        if not goal or not set(goal).issubset(self.arm.names):
            raise ValueError("Expected named joints of the selected arm")
        g = self.geom
        q = np.array([measured[n] for n in g.names])
        end = np.array([goal.get(n, measured[n]) for n in g.names])
        for p in (q, end):
            if not (np.isfinite(p).all() and (p >= g.model.lowerPositionLimit).all()
                    and (p <= g.model.upperPositionLimit).all()):
                raise ValueError("Measured pose or target outside joint limits")
        span = float(np.max(abs(end-q)))
        if span == 0:
            raise ValueError("No joint motion")
        self._update_opening(measured[self.finger])
        count = max(2, math.ceil(math.degrees(span)/.1))
        for k, point in enumerate(np.linspace(q, end, count+1)):
            if k % 8 == 0:
                cancel()
            if g.pin.computeCollisions(g.model, g.data, g.geom, g.gdata, point, True):
                raise ValueError("Pinocchio self collision")
        self.arm.start = np.array([measured[n] for n in self.arm.names])
        path = [np.degrees([goal.get(n, measured[n]) for n in self.arm.names])]
        estimate, track = sweep(self.arm, path, self.scene, count)
        contacts = self.mesh.check(self.arm.path(path, count), self.scene)
        if contacts or estimate["clearance_bound_mm"] <= 0:
            raise ValueError(f"Unresolved scene clearance: {contacts} {estimate}")
        cancel()
        return dict(geometry=estimate, samples=count+1, collision_pairs=len(g.geom.collisionPairs),
                    predicted_tip_delta_mm=((track[-1, 3:6]-track[0, 3:6])*1000).round(2).tolist(),
                    ruckig=timing(self.binary, span), interpolation="vendor joint_linear",
                    execution_allowed=False)
