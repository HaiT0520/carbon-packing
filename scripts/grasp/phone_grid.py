"""Generate and verify a dimensioned 5x3 ArUco target. No ROS or motor IO."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np

def model(width_mm):
    if not np.isfinite(width_mm) or width_mm <= 0:
        raise ValueError('Measure outside black edges, in mm')
    scale = width_mm / 43
    return dict(kind='grid',dict=cv2.aruco.DICT_5X5_100,ydown=True,
                marker_mm=7*scale,pitch_mm=9*scale,
                layout={str(i):[i%5,i//5] for i in range(15)})

def render():
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    img = np.full((29*40,47*40),255,np.uint8)
    for i in range(15):
        x,y = (2+9*(i%5))*40,(2+9*(i//5))*40
        draw = getattr(cv2.aruco, 'generateImageMarker', None) or cv2.aruco.drawMarker
        img[y:y+280,x:x+280] = draw(d,i,280)
    return img

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--width-mm',type=float)
    args=p.parse_args()
    dest=Path.home()/'.calib'
    dest.mkdir(exist_ok=True)
    if args.width_mm is None:
        grid=render()
        path=dest/'phone-grid.png'
        if not cv2.imwrite(str(path),grid): raise OSError(path)
    else:
        path=dest/'phone-board.json'
        with path.open('x') as out:
            json.dump(model(args.width_mm),out,indent=2)
        print('Expected outer height mm',args.width_mm*25/43)
    print(path)
