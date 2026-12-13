"""Use measured optics in the wrist image. No automatic hardware actions."""
import json
from pathlib import Path
import numpy as np
import cv2

PROFILE = Path(__file__).resolve().parents[2]/'config/vision/left_wrist_640x480.json'
OPTICS = json.loads(PROFILE.read_text())
K = np.array(OPTICS['matrix'])
DISTORTION = np.array(OPTICS['distortion'])


def feature(center,edges):
    # Preserve raw image segmentation. Rectify only the extracted measurements.
    points=np.array([center,[edges[0],321],[edges[1],321]],float)
    corrected=cv2.undistortPoints(points[:,None,:],K,DISTORTION,P=K)[:,0,:]
    x,y=corrected[0]
    return [float(x-corrected[1:,0].mean()),float(y)]


def fit_local(train,holdout,*,max_step_m,pose_id):
    """Map tool displacement in table XY at fixed height and orientation
    to rectified wrist feature change for a stationary pepper. XY in metres
    is relative to an independently established centered pose.
    """
    fit=np.asarray(train,float)
    check=np.asarray(holdout,float)
    for x in (fit,check):
        if x.ndim!=2 or x.shape[1]!=4 or len(x)<3 or not np.isfinite(x).all():
            raise ValueError('Expected dx_m, dy_m, u, v')
        if np.linalg.matrix_rank(np.c_[x[:,:2],np.ones(len(x))])!=3:
            raise ValueError('Need two independent directions')
    if not pose_id or not np.isfinite(max_step_m) or max_step_m<=0:
        raise ValueError('Missing pose or step')
    if not np.any(np.all(fit[:,:2]==0,axis=1)):
        raise ValueError('Missing independently centered sample')
    # Require independent metric validation samples, not repeated training views.
    if {tuple(r[:2]) for r in fit} & {tuple(r[:2]) for r in check}:
        raise ValueError('Repeated validation pose')
    design=np.c_[fit[:,:2],np.ones(len(fit))]
    A=np.linalg.lstsq(design,fit[:,2:],rcond=None)[0]
    J=A[:2].T
    if np.linalg.matrix_rank(J)<2:
        raise ValueError('Singular observation')
    errors=np.linalg.solve(J,(check[:,2:]-A[2]).T).T-check[:,:2]
    return dict(reference_px=A[2].tolist(),pixel_per_m=J.tolist(),
                residual_m=float(np.linalg.norm(errors,axis=1).max()),
                max_step_m=float(max_step_m),pose_id=pose_id,
                coordinates='rectified_wrist_B',execution_allowed=False)
