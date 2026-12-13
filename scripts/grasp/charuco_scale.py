"""Validate the supplied 12 x 9 ChArUco layout and estimate print scale using aligned depth."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from table import table_frame
from vendor_flow import calib


def layout():
    # ID 0 is the first white cell in row 0. Axes follow decoded marker corners.
    return {str(i):[2*(i%6)+1-(i//6)%2,i//6] for i in range(54)}


def detect(image):
    # Avoid refining a small marker into the adjacent checkerboard corner.
    cs,ids,_=cv2.aruco.detectMarkers(image,cv2.aruco.getPredefinedDictionary(5),
                                      parameters=calib.make_params(False))
    if ids is None or len(ids)<10:
        raise ValueError('Fewer than 10 recognized IDs')
    ids=ids.ravel().tolist()
    if len(set(ids))!=len(ids) or min(ids)<0 or max(ids)>53:
        raise ValueError('Unexpected marker IDs')
    xy=np.array([layout()[str(i)] for i in ids],float)
    px=np.array(cs).reshape(-1,4,2)
    H,_=cv2.findHomography(xy,px.mean(axis=1))
    local=cv2.perspectiveTransform(px,np.linalg.inv(H))-xy[:,None]
    if not np.allclose(local,[[-.375,-.375],[.375,-.375],[.375,.375],[-.375,.375]],atol=.15):
        raise ValueError('Marker orientation, pitch or grid mismatch')
    return cs,ids,xy,px.mean(axis=1)


def measure(folder,reference=None):
    rgb=cv2.imread(str(folder/'rgb.jpg'))
    cs,ids,xy,uv=detect(rgb)
    _,prev_ids,_,prev=detect(cv2.imread(str(folder/'before.jpg')))
    pairs=[(prev[prev_ids.index(n)],u) for n,u in zip(ids,uv) if n in prev_ids]
    if len(pairs)<10 or max(np.linalg.norm(u-v) for u,v in pairs)>3:
        raise ValueError('Table or board changed during capture')
    k=np.fromstring((folder/'calib.txt').read_text().splitlines()[1].split(' Inverse')[0],sep=' ')[:4]
    K=np.array([[k[0],0,k[2]],[0,k[1],k[3]],[0.,0.,1.]])
    _,_,_,_,_,n,h,_,_=table_frame(folder)
    rays=np.c_[uv,np.ones(len(uv))]@np.linalg.inv(K).T
    xyz=rays*(h/(rays@n))[:,None]
    coef,_,rank,_=np.linalg.lstsq(np.c_[xy,np.ones(len(xy))],xyz,rcond=None)
    if rank!=3:raise ValueError('Degenerate board')
    pitch=np.linalg.norm(coef[:2],axis=1)*1000
    scale=float(pitch.mean())
    model=dict(kind='charuco',dict=5,ydown=True,square_mm=scale,
               marker_mm=.75*scale,layout=layout())
    candidate=folder/'board-candidate.json'
    candidate.write_text(json.dumps(model,indent=2))
    b=calib.Board(str(reference or candidate))
    pose=calib.solve_board_pose(b,cs,ids,K,np.zeros(5))
    if not pose:raise ValueError('No PnP')
    center=np.array([5.5,4.,0.])*b.square_m
    p=pose['R']@center+pose['t']
    dz=float(1000*(p[2]-p[2]*h/(p@n)))
    return dict(ids=len(ids),pitch_xy_mm=pitch.tolist(),marker_mm=model['marker_mm'],
                rms_px=pose['rms_px'],center_dz_mm=dz,
                scale_source=str(reference or candidate),
                independent_geometry_ok=bool(reference and abs(dz)<5 and pose['rms_px']<3),
                execution_allowed=False)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--reference',type=Path)
    args=p.parse_args()
    print(json.dumps(measure(args.folder,args.reference),indent=2))
