"""Estimate a uniform-density upright pepper from a registered RGB-D capture.

The rounded solid has horizontal elliptical slices. Unseen back and bottom
surfaces are model assumptions, not measured points. No robot I/O.
"""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from scipy.optimize import least_squares
from table import CONFIG, table_frame, measure


def estimate(folder):
    scene = measure(folder)
    target = scene['yellow_visible_surface']
    if not target or target['rgb_clipped']:
        raise ValueError('No single complete yellow body')
    uv, valid, x, y, z, normal, drop, forward, left = table_frame(folder)
    image = cv2.imread(str(folder/'rgb.jpg'))
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (19,105,110), (36,255,255))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    idx, = np.flatnonzero(stats[1:,4] > 500)+1
    mask = np.uint8(labels==idx)
    outline = cv2.convexHull(cv2.findNonZero(mask))[:,0,:].astype(float)
    inner = cv2.erode(mask, np.ones((5,5),np.uint8))
    u,v = np.moveaxis(np.rint(uv).astype(int),-1,0)
    inside = valid & (u>=0) & (u<640) & (v>=0) & (v<480)
    good = inside & (inner[v.clip(0,479),u.clip(0,639)]>0)
    good &= (z>.005) & (z<.14) & (abs(x-target['left_m'])<.08) & (abs(y-target['forward_m'])<.09)
    cloud = np.column_stack((x[good],y[good],z[good]))*1000
    if len(cloud)<150:
        raise ValueError('Not enough registered body depth')
    # Tangent half-planes through the camera and contour supporting lines.
    intr = np.fromstring((folder/'calib.txt').read_text().splitlines()[1].split(' Inverse')[0],sep=' ')[:4]
    theta = np.arange(48)*np.pi/24
    directions = np.stack([np.cos(theta),np.sin(theta)],1)
    support = (directions@outline.T).max(1)
    normals = np.column_stack([directions*intr[:2], directions@intr[2:]-support])
    normals /= np.linalg.norm(normals,axis=1)[:,None]
    planes = normals @ np.column_stack((left,forward,-normal))
    bias = (normals@normal)*drop*1000
    levels = np.linspace(0,1,161)
    def radii(t, exponent, taper):
        return np.maximum(0.,1-abs(2*t-1)**exponent)**(1/exponent)*(1+taper*(2*t-1))
    def error(q, exponent):
        cx,cy,rx,ry,height,taper=q
        h = levels*height
        support_r = np.hypot(planes[:,0]*rx,planes[:,1]*ry)
        outline_res = (bias + planes[:,0]*cx + planes[:,1]*cy +
                       (planes[:,2,None]*h+support_r[:,None]*radii(levels,exponent,taper)).max(1))
        # Radial residual along a superellipse in a vertical section.
        a = 2*cloud[:,2]/height-1
        b = np.hypot((cloud[:,0]-cx)/rx,(cloud[:,1]-cy)/ry)/(1+taper*a.clip(-1,1))
        depth_res = ((abs(a)**exponent+b**exponent)**(1/exponent)-1)*height/2
        return np.r_[outline_res,depth_res[::max(1,len(cloud)//60)],taper*12,(rx-ry)*.65]
    fits=[]
    for power in (2.,2.5,3.,4.,5.):
        init = [*np.median(cloud[:,:2],0),38.,38.,np.percentile(cloud[:,2],97),0.]
        result = least_squares(error,init,args=(power,),loss='soft_l1',f_scale=2.,
                     bounds=([-500,0,12,12,25,-.3],[500,1000,90,90,150,.3]))
        if not result.success: continue
        cx,cy,rx,ry,height,taper=result.x
        weights = radii(levels,power,taper)**2
        # Equal-height layers of volume pi*rx*ry*weight*dz.
        zbar = height*np.average(levels,weights=weights)
        widths = 2*np.array([rx,ry])*radii(zbar/height,power,taper)
        fits.append(dict(power=power,cost=round(float(result.cost),2),
             centre_mm=np.round([cx,cy,zbar],2).tolist(),body_height_mm=round(height,2),
             span_at_centre_mm=widths.round(2).tolist(),
             maximum_span_mm=(2*np.array([rx,ry])*np.sqrt(max(weights))).round(2).tolist(),
             taper=round(taper,3),silhouette_rms_mm=round(np.sqrt(np.mean(result.fun[:48]**2)),2)))
    if not fits: raise ValueError('No converged body shape')
    fits.sort(key=lambda f:f['cost'])
    best = fits[0]
    base = np.array(best['centre_mm'])+[0,CONFIG['nominal_camera_forward_m']*1000,0]
    return dict(execution_allowed=False,uniform_density=True,registered_points=len(cloud),
        axes='left, forward, above table; xy relative to camera unless marked nominal_base',
        nominal_base_mm=base.round(2).tolist(),best=best,shape_sensitivity_mm=
        np.ptp([f['centre_mm'] for f in fits],axis=0).round(2).tolist(),alternates=fits[1:],
        notes='Height-integrated solid. Single view; stem, occluded surfaces and camera mounting add unquantified uncertainty.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path)
    print(json.dumps(estimate(parser.parse_args().capture),indent=2))
