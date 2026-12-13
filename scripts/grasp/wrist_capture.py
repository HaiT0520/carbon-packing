"""Bounded, read-only B camera calibration capture via the existing monitor."""
import argparse
import json
import time
from pathlib import Path
from urllib.request import urlopen
import cv2
import numpy as np

PATTERN=(8,5)
GRID=np.mgrid[:8,:5].T.reshape(-1,2).astype(np.float64)
cv2.setNumThreads(1)


def detect(gray, thorough=False):
    if gray.shape != (480,640):
        raise ValueError('Expected 640x480 wrist B')
    flags=cv2.CALIB_CB_NORMALIZE_IMAGE
    if thorough:
        flags |= cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY
    ok,p=cv2.findChessboardCornersSB(gray,PATTERN,flags)
    if not ok:
        return None
    p=p.reshape(5,8,2)
    if p[0,0,0]>p[-1,-1,0]:
        p=p[::-1,::-1]
    return p.reshape(-1,2).copy()


def snapshot():
    with urlopen('http://127.0.0.1:8770/snapshot/hand_b', timeout=2) as f:
        raw=f.read()
    return raw,cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_GRAYSCALE)


def capture(folder,seconds):
    folder.mkdir(parents=True,exist_ok=False)
    start=time.monotonic()
    kept=[]
    n=0
    while time.monotonic()-start<seconds:
        raw,gray=snapshot()
        p=detect(gray)
        if p is not None:
            # Store one of each distinct view. Repeated, stationary frames
            # are not independent calibration observations.
            delta=min([np.sqrt(np.mean((p-q)**2)) for q in kept]+[1e6])
            if delta>5 and len(kept)<120:
                i=len(kept)
                kept.append(p)
                (folder/f'{i:03}.jpg').write_bytes(raw)
                line=dict(sample=i,time=time.time(),xy=p.mean(0).round(1).tolist(),
                          size=np.ptp(p,axis=0).round(1).tolist())
                print(json.dumps(line),flush=True)
        if n%5==0:
            (folder/'latest.jpg').write_bytes(raw)
        n+=1
        time.sleep(.1)
    print('read',n,'kept',len(kept),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    ap.add_argument('--seconds',type=float,default=60)
    args=ap.parse_args()
    capture(args.output,args.seconds)
