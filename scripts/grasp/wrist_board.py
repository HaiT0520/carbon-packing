"""Generate the exact binary 9 x 6 calibration target for a landscape phone."""
from pathlib import Path
import cv2
import numpy as np


def board():
    target = np.full((1120,1600),255,np.uint8)
    for y in range(6):
        for x in range(9):
            if (x+y)%2==0:
                target[80+y*160:240+y*160,80+x*160:240+x*160]=0
    return target


if __name__=='__main__':
    p=Path(__file__).resolve().parents[2]/'docs/calibration/wrist-B.png'
    p.parent.mkdir(exist_ok=True,parents=True)
    im=board()
    assert cv2.findChessboardCornersSB(cv2.resize(im,(400,280)),(8,5))[0]
    if not cv2.imwrite(str(p),im):
        raise OSError(p)
    print(p)
