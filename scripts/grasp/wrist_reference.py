"""Stationary reference check. Hand placement is not a motion calibration."""
from pathlib import Path
import argparse
import json
import time
from wrist_capture import np, cv2, GRID, detect, snapshot


def reference(p,cfg,gap_mm):
    K,D=np.array(cfg['matrix']),np.array(cfg['distortion'])
    grid=np.column_stack(((GRID-[3.5,2])*cfg['grid_width_mm']/9,np.zeros(40)))
    if not np.isfinite(p).all() or (gap_mm is not None and (not np.isfinite(gap_mm) or gap_mm<=0)):
        raise ValueError('Invalid reference')
    ok,rv,t=cv2.solvePnP(grid,p,K,D)
    if not ok or t[2,0]<=0:
        raise ValueError('Missing reference')
    R=cv2.Rodrigues(rv)[0]
    if R[0,0]<=0 or R[1,1]<=0 or R[2,2]<=0:
        raise ValueError('Unexpected board orientation')
    def pixel(points):
        return cv2.projectPoints(np.array(points,float),rv,t,K,D)[0].reshape(-1,2)
    rms=np.sqrt(np.mean(np.sum((pixel(grid)-p)**2,axis=1)))
    if gap_mm is None:
        return dict(grid_center_px=pixel([[0,0,0]])[0].tolist(),grid_rms_px=float(rms),
                    optical_depth_mm=float(t[2,0]),gap_mm=None,execution_allowed=False)
    # Board axes are screen right and down. CAD center of the pads is
    # (-0.8,0.5,17.6) mm in left_gripper_tip_middle_link.
    depth=-(gap_mm+17.6)
    tcp=pixel([[-.8,.5,depth]])[0]
    tip=pixel([[0,0,-gap_mm]])[0]
    center=pixel([[0,0,0]])[0]
    # Conditional camera-from-tool pose. Retain the placement assumptions.
    Rct=R @ np.diag([-1.,-1.,1.])
    tct=t.ravel()-Rct @ np.array([-.8,.5,gap_mm+17.6])
    return dict(grid_center_px=center.tolist(),estimated_tip_mid_px=tip.tolist(),
                estimated_tcp_px=tcp.tolist(),grid_rms_px=float(rms),gap_mm=gap_mm,
                optical_depth_mm=float(t[2,0]),camera_from_tool_R=Rct.tolist(),
                camera_from_tool_t_mm=tct.tolist(),camera_origin_in_tool_mm=(-Rct.T@tct).tolist(),
                source='manual board placement',execution_allowed=False)


def capture(folder,count=12):
    folder.mkdir(exist_ok=False)
    for i in range(count):
        raw,_=snapshot()
        (folder/f'{i:03}.jpg').write_bytes(raw)
        time.sleep(.105)


def measure(folder,cfg,gap):
    valid=[]
    for f in sorted(folder.glob('*.jpg')):
        p=detect(cv2.imread(str(f),0),True)
        if p is not None:
            valid.append(reference(p,cfg,gap))
    summary={}
    if valid:
        for key in ('grid_center_px','estimated_tip_mid_px','estimated_tcp_px',
                    'grid_rms_px','optical_depth_mm','camera_origin_in_tool_mm'):
            if key not in valid[0]:
                continue
            vals=[row[key] for row in valid]
            summary[key]=np.median(vals,axis=0).tolist()
    return dict(execution_allowed=False,frames=len(valid),median=summary,measurements=valid)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('intrinsics',type=Path)
    ap.add_argument('--gap-mm',type=float,help='Measured physical tip-to-board separation, never optical distance')
    args=ap.parse_args()
    print(json.dumps(measure(args.folder,json.loads(args.intrinsics.read_text()),args.gap_mm),
                     indent=2,allow_nan=False))
