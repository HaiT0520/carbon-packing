"""One exclusive wrist acquisition in the factory mode. Does not open CAN or start ROS."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import cv2
import numpy as np
from vendor_flow import calib


def observation(image,board):
    if image.shape[:2]!=(720,1280):
        raise ValueError('Wrong capture size')
    cs,ids=calib.detect(image,board)
    if len(set(ids))!=len(ids):
        raise ValueError('Duplicate ID')
    obj,_,used=board.object_points(ids)
    if len(used)<10:
        raise ValueError(f'Insufficient board markers ({len(used)})')
    by_id={i:c.reshape(4,2) for c,i in zip(cs,ids)}
    uv=np.vstack([by_id[i] for i in used])
    return dict(obj=obj.tolist(),ipts=uv.tolist(),ids=used,n=len(used),
                cov=float(np.mean(np.ptp(uv,axis=0)/[1280,720])))


def capture(dev,fmt):
    dev=Path(dev)
    if dev.parent!=Path('/dev/v4l/by-path') or not dev.is_symlink():
        raise ValueError('Use verified USB by-path link')
    resolved=dev.resolve(strict=True)
    inode=resolved.stat().st_ino
    handles=subprocess.run(['fuser',str(resolved)],capture_output=True)
    if handles.returncode!=1 or handles.stdout.strip() or handles.stderr.strip():
        raise ValueError(f'Cannot confirm exclusive ownership of {resolved}')
    cap=cv2.VideoCapture(str(dev),cv2.CAP_V4L2)
    try:
        if not cap.isOpened(): raise OSError(dev)
        cap.set(cv2.CAP_PROP_FOURCC,cv2.VideoWriter_fourcc(*fmt))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT,720)
        cap.set(cv2.CAP_PROP_FPS,10 if fmt=='YUYV' else 15)
        if int(cap.get(cv2.CAP_PROP_FOURCC))!=cv2.VideoWriter_fourcc(*fmt):
            raise ValueError('Mode mismatch')
        for _ in range(12):
            ok,img=cap.read()
            if not ok or img is None or img.shape[:2]!=(720,1280):
                raise OSError(f'Bad frame from {dev}')
        stamp=time.monotonic_ns()
    finally:
        cap.release()
    if resolved!=dev.resolve(strict=True) or resolved.stat().st_ino!=inode: raise OSError('Device changed')
    return img,stamp


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('device',type=Path)
    p.add_argument('new_folder',type=Path)
    p.add_argument('--board',type=Path,default=Path.home()/'.calib/board.json')
    p.add_argument('--fmt',choices=['YUYV','MJPG'],default='YUYV')
    args=p.parse_args()
    folder=args.new_folder.resolve()
    if Path.home()/'.calib' not in folder.parents:raise ValueError('Use ~/.calib')
    folder.mkdir(parents=True,exist_ok=False)
    img,stamp=capture(args.device,args.fmt)
    if not cv2.imwrite(str(folder/'image.png'),img):raise OSError(folder)
    sample=dict(device=str(args.device),fmt=args.fmt,read_ns=stamp,execution_allowed=False)
    if args.board.exists(): sample.update(observation(img,calib.Board(str(args.board))))
    (folder/'static.json').write_text(json.dumps(sample))
    print({k:v for k,v in sample.items() if k not in ('obj','ipts')})
