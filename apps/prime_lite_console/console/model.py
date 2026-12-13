"""SI domain model. Display metadata is never a live motion envelope."""

import json
import math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL = json.loads((ROOT / "model.json").read_text(encoding="utf8"))
MOTORS = {m["name"]: m for m in MODEL["motors"]}
NAMES = tuple(MOTORS)
IDS = {m["id"]: n for n, m in MOTORS.items()}
GRIP = (NAMES[7], NAMES[15])
ARMS = tuple(n for n in NAMES if n not in GRIP)
JOINTS = MODEL["joints"]
LIMITS = {j["name"]: j["display_range_si"] for j in JOINTS if j["name"] in MOTORS}
LINK = {j["name"]: j["child"] for j in JOINTS}
MODES = {"sim": "离线模拟", "play": "日志回放", "read": "ROS 只读", "grip": "原厂 16 轴"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value):
    require(type(value) in (float, int) and math.isfinite(value), "数据非有限或类型错误")
    return float(value)


def show(n, v):
    return v * 2000 if n in GRIP else math.degrees(v)


def si(n, v):
    return v / 2000 if n in GRIP else math.radians(v)


def unit(n):
    return "mm" if n in GRIP else "°"


def rotate(axis, angle):
    x, y, z = axis
    k = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * (k @ k)


def origin(j):
    r, p, y = j["rpy_rad"]
    return rotate([0, 0, 1], y) @ rotate([0, 1, 0], p) @ rotate([1, 0, 0], r)


ORIGINS = [origin(j) for j in JOINTS]


def fk(q):
    """Missing links stay missing. The origin of a joint precedes its own rotation."""
    rot = {MODEL["root"]: np.eye(3)}
    xyz = {MODEL["root"]: np.zeros(3)}
    for j, base in zip(JOINTS, ORIGINS):
        parent, child = j["parent"], j["child"]
        if parent not in rot:
            continue
        xyz[child] = xyz[parent] + rot[parent] @ j["xyz_m"]
        R = rot[parent] @ base
        n = j.get("mimic", j["name"])
        if j["kind"] != "fixed":
            if n not in q:
                if j["kind"] == "prismatic":
                    del xyz[child]
                continue
            if j["kind"] == "revolute":
                R = R @ rotate(j["axis"], q[n])
            else:
                xyz[child] += R @ j["axis"] * q[n]
        rot[child] = R
    return xyz
