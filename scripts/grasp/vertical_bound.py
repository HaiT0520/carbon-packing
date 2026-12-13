"""Offline upper bound on Prime Lite forward reach with the left tool pointing down.

Split at the shoulder yaw origin. In tip coordinates the world horizontal
projection is the xy plane for a vertical tool. Maximize the proximal forward
component and the distal horizontal norm separately. Neither depends on the
shoulder yaw angle. The maxima may be incompatible, so this is an upper bound.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from elbow import Arm, CONFIG


def upper_bound(arm, step_deg=3.0):
    if not 1 <= step_deg <= 10:
        raise ValueError('Use a step between 1 and 10 degrees')
    if len(arm.names) != 7 or arm.names[2] != 'left_shoulder_yaw':
        raise ValueError('Expected the left 7-axis family')
    R, t = arm.local[:, :3, :3], arm.local[:, :3, 3]
    lengths = np.linalg.norm(t, axis=1)
    widths = np.zeros(7)
    grids = {}
    for i in [0, 1, 3, 4, 5, 6]:
        lo, hi = arm.bounds[:, i]
        n = int(np.ceil(np.degrees(hi-lo)/step_deg))
        widths[i] = (hi-lo)/n
        angles = np.linspace(lo, hi, n+1)
        grids[i] = R[i] @ Rotation.from_rotvec(angles[:, None]*arm.axes[i]).as_matrix()

    # World coordinate of shoulder yaw origin. Row vectors throughout.
    p = t[2][None, :]
    for i in [1, 0]:
        p = (p @ grids[i].transpose(0, 2, 1) + t[i]).reshape(-1, 3)
    proximal = float(-p[:, 1].min())

    # Vector from shoulder yaw to tip, expressed successively in distal frames.
    # Each rotation changes coordinates, never the physical length of a link.
    v = np.zeros((1, 3))
    for i in [3, 4, 5]:
        v = ((v + t[i]) @ grids[i]).reshape(-1, 3)
    distal = 0.
    for rot in grids[6]:
        tip = ((v + t[6]) @ rot + t[7]) @ R[7]
        distal = max(distal, float(np.sqrt((tip[:, :2]**2).sum(axis=1).max())))

    # For a rotation with angular rate |axis|, the second derivative of
    # the rotated vector has norm <= |axis|^2 * length. Linear interpolation
    # error per coordinate is <= h^2 max|f''| / 8. Sum these for multilinear
    # interpolation; the norm of a convex combination never exceeds the
    # largest sampled norm. Bound vectors before taking norms, not vice versa.
    radii = np.zeros(7)
    for i in (0, 1):
        radii[i] = lengths[i+1:3].sum()
    for i in (3, 4, 5, 6):
        radii[i] = lengths[3:i+1].sum()
    error = float((widths**2*(arm.axes**2).sum(axis=1)*radii).sum()/8)
    return dict(proximal_m=proximal, distal_m=distal, interpolation_error_m=error,
                forward_upper_m=proximal+distal+error, step_deg=step_deg)


def report(snapshot, scene, step):
    arm = Arm(snapshot)
    data = upper_bound(arm, step)
    target = scene['yellow_visible_surface']
    if not target or target['rgb_clipped']:
        raise ValueError('Need an unclipped yellow target')
    nominal = CONFIG['nominal_camera_forward_m'] + target['forward_m']
    return dict(execution_allowed=False, **data, nominal_target_forward_m=nominal,
                nominal_excess_m=nominal-data['forward_upper_m'],
                scope='URDF left tip frame +Z vertically down, no collision or height constraints. '
                      'Camera offset uncalibrated. Visible surface median is not a measured grasp centre.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('scene', type=Path)
    parser.add_argument('--step', type=float, default=3.)
    args = parser.parse_args()
    print(json.dumps(report(args.snapshot, json.loads(args.scene.read_text()), args.step), indent=2))
