"""Pure planning helpers for short Prime Lite joint_linear moves. Units are radians."""
import math
import numpy as np


def next_goal(measured, destination, near=False):
    """Subdivide the remaining line evenly. Recompute from feedback after each leg."""
    p, q = np.asarray(measured, float), np.asarray(destination, float)
    if p.shape != (7,) or q.shape != (7,) or not np.isfinite([p, q]).all():
        raise ValueError('Expected two finite 7-axis arm poses')
    span = float(abs(q-p).max())
    cap = math.radians(12 if near else 22)
    # Leave some room for feedback motion during the collision calculation.
    count = max(1, math.ceil(span / (cap * .96)))
    return (q.copy() if count == 1 else p + (q-p)/count), count == 1


def timing(start, target, speed, near=False, scale=1., *, visual=False):
    if not target or not .05 <= scale <= 1 or not 0 < speed <= .5:
        raise ValueError('Invalid joint plan')
    delta = np.array([target[k]-start[k] for k in target])
    if not np.isfinite(delta).all():
        raise ValueError('Invalid joint data')
    span = float(abs(delta).max())
    if span > math.radians(12 if near else 22):
        raise ValueError('Replan from current feedback')
    # Visual planning restores the earlier arm speed. Legacy callers keep their cap.
    cap = (.16 if near else .28) if visual else (.12 if near else .18)
    scale = min(scale, cap)
    return scale, max(.8, span/(scale*speed))


def check_hold(geom, measured, targets, cancel):
    """Check the simultaneous motion, including any correction to the idle arm."""
    start = np.array([measured[n] for n in geom.names])
    end = np.array([targets.get(n, measured[n]) for n in geom.names])
    for point in (start, end):
        if not (np.isfinite(point).all() and (point >= geom.model.lowerPositionLimit).all()
                and (point <= geom.model.upperPositionLimit).all()):
            raise ValueError('Joint limits')
    count = max(2, math.ceil(math.degrees(abs(end-start).max())/.1))
    for i, point in enumerate(np.linspace(start, end, count+1)):
        if i % 8 == 0:
            cancel()
        if geom.pin.computeCollisions(geom.model, geom.data, geom.geom, geom.gdata, point, True):
            raise ValueError('Bimanual self collision')
