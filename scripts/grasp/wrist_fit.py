"""Estimate left wrist intrinsics. Does not infer tool or table extrinsics."""
import argparse
import json
from pathlib import Path
from wrist_capture import GRID,detect,cv2,np


def read(folders):
    paths=[p for f in folders for p in sorted(f.glob('[0-9][0-9][0-9].jpg'))]
    samples=[]
    for p in paths:
        gray=cv2.imread(str(p),0)
        seen=detect(gray)
        if seen is None:
            continue
        samples.append((str(p),seen))
    return samples


def fit(samples,width_mm):
    if len(samples)<8 or not np.isfinite(width_mm) or width_mm<=0:
        raise ValueError('Need multiple distinct views and measured grid width')
    grid=np.column_stack((GRID*width_mm/9,np.zeros(len(GRID)))).astype('float32')
    train=[i for i in range(len(samples)) if i%5!=1]
    hold=[i for i in range(len(samples)) if i%5==1]

    def solve(ids):
        return cv2.calibrateCamera([grid]*len(ids),[samples[i][1] for i in ids],
            (640,480),None,None,flags=cv2.CALIB_FIX_K3|cv2.CALIB_ZERO_TANGENT_DIST|cv2.CALIB_USE_LU)

    def errors(K,D,ids):
        values=[]
        for i in ids:
            xy=samples[i][1]
            ok,r,t=cv2.solvePnP(grid,xy,K,D)
            if not ok:
                raise ValueError('Board pose')
            projected=cv2.projectPoints(grid,r,t,K,D)[0].reshape(-1,2)
            values.append(float(np.sqrt(np.mean(np.sum((xy-projected)**2,axis=1)))))
        return np.array(values)

    for _ in range(3):
        rms,K,D,rv,tv=solve(train)
        residual=errors(K,D,train)
        cutoff=np.median(residual)+4.5*max(.03,np.median(abs(residual-np.median(residual))))
        filtered=[i for i,e in zip(train,residual) if e<=cutoff]
        if train==filtered or len(filtered)<6:
            break
        train=filtered
    rms,K,D,rv,tv=solve(train)
    valid=errors(K,D,hold)
    cloud=np.vstack([samples[i][1] for i in train])
    return dict(camera='hand_b',size=[640,480],grid_width_mm=width_mm,
        model='pinhole_k1_k2',matrix=K.tolist(),distortion=D.ravel().tolist(),
        training_views=len(train),heldout_views=len(hold),excluded=len(samples)-len(train)-len(hold),
        rms_px=rms,heldout_rms_px=valid.tolist(),heldout_median_px=float(np.median(valid)),
        extent_px=[cloud.min(0).tolist(),cloud.max(0).tolist()],
        heldout_names=[samples[i][0] for i in hold],execution_allowed=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',nargs='+',type=Path)
    parser.add_argument('--width-mm',type=float,required=True)
    args=parser.parse_args()
    print(json.dumps(fit(read(args.folders),args.width_mm),indent=2,allow_nan=False))
