"""Recompute the yellow pepper and open gripper estimates from archived data only."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'scripts/grasp'))
from elbow import Arm
from finger_depth import DepthPair, refine_pair, score_pair
from pepper import estimate

TABLE = HERE / 'grasp/table-20261212-223416-6Oa6'
NEAR = HERE / 'grasp/near-20261212-223101-jVTc'


def observation(camera, key):
    record = json.loads((NEAR / (key + '.json')).read_text())
    image = cv2.imread(str(NEAR / (key + '-head.jpg')))
    cloud = camera.points(NEAR / key, image)
    center = np.array(record['fit']['center'])
    return cloud[np.linalg.norm(cloud - center, axis=1) < .13], center, record['gap']


def main():
    pepper = estimate(TABLE)
    width = max(pepper['best']['maximum_span_mm']) / 1000
    arm = Arm(NEAR / 'edge.json')
    with (NEAR / 'run.jsonl').open() as stream:
        rows = map(json.loads, stream)
        joints = next(r['data']['q'] for r in rows if r['event'] == 'measure')
    rotation = arm.fk(np.array([joints[n] for n in arm.names]))[-1, :3, :3]
    camera = DepthPair(TABLE)
    first, second = 'look-04-first', 'look-05-first'
    cloud, seed, gap = observation(camera, first)
    check_cloud, _, check_gap = observation(camera, second)
    fit = refine_pair(camera, NEAR / first, cloud, seed, rotation, gap, (gap - width) / 2)
    check = score_pair(camera, NEAR / second, check_cloud, fit, (check_gap - width) / 2)
    print(json.dumps(dict(pepper_center_mm=pepper['nominal_base_mm'],
                          width_mm=width * 1000, gap_mm=gap * 1000,
                          finger_center_m=fit['center'], **check), indent=2))


if __name__ == '__main__':
    main()
