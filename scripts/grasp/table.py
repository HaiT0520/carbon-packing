"""Estimate the worktable from a stationary RGB/depth sample. No arm interface."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / "config/worktable.json").read_text())


def project(folder):
    lines = (folder / "calib.txt").read_text().splitlines()
    if any(any(float(k) for k in line.split()[-5:]) for line in lines[:2]):
        raise ValueError("Expected rectified image or zero distortion")
    a, b, rot, t, scale = [np.array(line.split()[:n], float)
                           for line, n in zip(lines, (4, 4, 9, 3, 1), strict=True)]
    raw = np.fromfile(folder / "depth.raw", np.uint16).reshape(12, 480, 848)
    z = np.median(raw, axis=0) * scale
    y, x = np.indices(z.shape)
    rays = np.stack([(x-a[2])/a[0], (y-a[3])/a[1], np.ones_like(x)], -1)
    points = (rays * z[..., None]) @ rot.reshape(3, 3) + t
    uv = points[..., :2] / points[..., 2:] * b[:2] + b[2:]
    return points, uv, (z > .15) & (z < 1.6)


def plane(points):
    if len(points) < 1200:
        raise ValueError("Insufficient planar support")
    origin = points.mean(0)
    n = np.linalg.svd(points-origin, full_matrices=False)[2][-1]
    n *= np.sign(n[2])
    return n, float(n @ origin)


def table_frame(folder):
    p, uv, valid = project(folder)
    u, v = np.moveaxis(uv, -1, 0)
    center = valid & (u > 80) & (u < 560) & (v > 225) & (v < 480)
    q = p[center]
    # Find the dominant plane under the head, then refine on its inliers.
    rng = np.random.default_rng(18)
    if len(q) < 1200:
        raise ValueError("Missing table")
    sample = q[rng.integers(len(q), size=(150, 3))]
    normal = np.cross(sample[:, 1]-sample[:, 0], sample[:, 2]-sample[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    normal *= np.sign(normal[:, 2:3])
    scores = (np.abs(q[::20] @ normal.T - (normal*sample[:, 0]).sum(1)) < .009).sum(0)
    scores[(normal[:, 1] < .45) | (normal[:, 2] < .4)] = 0
    i = scores.argmax()
    n, h = normal[i], normal[i] @ sample[i, 0]
    for tol in (.012, .008, .006):
        n, h = plane(q[np.abs(q @ n - h) < tol])
    forward = np.array([0., 0., 1.]) - n*n[2]
    forward /= np.linalg.norm(forward)
    left = np.cross(forward, n)
    x, y, height = p @ left, p @ forward, h - p @ n
    return uv, valid, x, y, height, n, h, forward, left


def measure(folder):
    uv, valid, x, y, height, n, h, forward, left = table_frame(folder)
    u, v = np.moveaxis(uv, -1, 0)
    flat = valid & (np.abs(height) < .009) & (y > 0) & (y < 1.3)
    # In each strip estimate the far boundary. A missing near edge is not
    # replaced by the bottom row of the depth image.
    strips = []
    for c in np.arange(-.36, .37, .03):
        m = flat & (abs(x-c) < .014)
        if m.sum() >= 80:
            strips.append((c, np.percentile(y[m], 99.7)))
    if len(strips) < 10:
        raise ValueError("Far edge not established")
    strips = np.asarray(strips)
    for _ in range(3):
        if len(strips) < 10 or np.ptp(strips[:, 0]) < .35:
            raise ValueError("Far edge lacks lateral support")
        slope, far = np.polyfit(*strips.T, 1)
        residual = strips[:, 1] - slope*strips[:, 0] - far
        strips = strips[np.abs(residual) < .012]
    if len(strips) < 10 or np.ptp(strips[:, 0]) < .35:
        raise ValueError("Unstable far edge")
    near = far - CONFIG['depth_m']*np.hypot(1., slope)
    if near <= 0 or np.percentile(y[flat & (np.abs(x) < .25)]-slope*x[flat & (np.abs(x) < .25)], 2) < near-.025:
        raise ValueError("Check tabletop orientation and dimensions")
    # Cyan background and gripper are excluded by hue, depth and plane height.
    im = cv2.imread(str(folder/'rgb.jpg'))
    if im is None or im.shape[:2] != (480, 640):
        raise ValueError("Expected head RGB at 640 x 480")
    yellow = cv2.inRange(cv2.cvtColor(im, cv2.COLOR_BGR2HSV), (19, 105, 110), (36, 255, 255))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(yellow)
    ids = np.where(stats[1:, 4] > 500)[0] + 1
    target = None
    if len(ids) == 1:
        l, top, w, hh, _ = stats[ids[0]]
        m = valid & (u >= l) & (u < l+w) & (v >= top) & (v < top+hh)
        m &= (height > .025) & (height < .14) & (y > near+slope*x) & (y < far+slope*x)
        m &= labels[np.clip(v.astype(int), 0, 479), np.clip(u.astype(int), 0, 639)] == ids[0]
        if m.sum() >= 100:
            target = dict(left_m=np.median(x[m]), forward_m=np.median(y[m]),
                          above_table_m=np.percentile(height[m], 97),
                          rgb_clipped=bool(top+hh >= 480 or l+w >= 640 or l == 0 or top == 0))
    return dict(frame="head RGB, projected horizontally onto table", execution_allowed=False,
                table_drop_m=h, edge_angle_deg=np.degrees(np.arctan(slope)),
                slope=float(slope), far_m=far, near_inferred_m=near, strips=len(strips),
                far_fit_rms_mm=float(np.sqrt(np.mean(residual**2))*1000),
                near_outside_view=bool((flat[-1] & (np.abs(x[-1]) < .30)).sum() > 25),
                yellow_visible_surface=target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(measure(parser.parse_args().folder), indent=2))
