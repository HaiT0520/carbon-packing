"""Reconstruct a completed approach from stored feedback. No motor or camera I/O."""
import json
from pathlib import Path
import argparse
import numpy as np
import cv2
from elbow import Arm,CONFIG
from effort_path import Gravity
from visual_feedback import jaw_view, yellow


def replay(d):
    capture=Path((d/'live-capture.txt').read_text().splitlines()[0])
    scene=json.loads((capture/'scene.json').read_text())
    a=Arm(d/'model-open.json')
    fit=json.loads((d/'pepper.json').read_text())
    goal=np.array(fit['nominal_base_mm'])*[.001,-.001,.001]
    goal[2]+=CONFIG['nominal_camera_height_m']-scene['table_drop_m']
    rows=[json.loads(line) for line in (d/'run.jsonl').read_text().splitlines()]
    samples=[x for x in rows if x['event']=='hover' and x['data'].get('plan')]
    gravity=Gravity(a.names,samples[0]['data']['q'])
    track=[]
    for row in samples:
        state=row['data']['q']
        q=np.array([state[n] for n in a.names])
        err=(a.fk(q)[-1,:3,3]-goal)*1000
        track.append(dict(time_s=round(row['time']-samples[0]['time'],3),
                          lateral_mm=round(float(err[0]),2), short_mm=round(float(err[1]),2),
                          above_mm=round(float(err[2]),2),
                          static_Nm=round(float(max(abs(gravity(q,state['left_gripper'])))),3),
                          clamps=row['data']['move_counts']['limit_clamped']))
    return dict(execution_allowed=False, source=d.name, samples=len(track),
                closest_lateral=min(track,key=lambda r:abs(r['lateral_mm'])),
                furthest_crossing=min(track,key=lambda r:r['lateral_mm']),
                peak_static_Nm=max(r['static_Nm'] for r in track), last=track[-1],
                head_before=yellow(cv2.imread(str(d/'before-head.jpg'))),
                head_after=yellow(cv2.imread(str(d/'after-head.jpg'))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trial',type=Path)
    p.add_argument('--wrist',type=Path,nargs='*',default=[])
    args=p.parse_args()
    summary=replay(args.trial)
    summary['other_wrist_examples']={str(f):jaw_view(cv2.imread(str(f))) for f in args.wrist}
    print(json.dumps(summary,indent=2))
