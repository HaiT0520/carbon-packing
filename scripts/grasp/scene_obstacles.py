"""Convex obstacle models from one registered table scan."""
from scipy.spatial import ConvexHull
import numpy as np
from review import collision_pose
from table import table_frame, CONFIG
import coal

def solid(points):
    hull=ConvexHull(points)
    vertices=coal.StdVec_Vec3s()
    triangles=coal.StdVec_Triangle()
    remap={}
    for i in hull.vertices:
        remap[i]=len(vertices);vertices.append(points[i])
    for (i,j,k),eq in zip(hull.simplices,hull.equations):
        if np.cross(points[j]-points[i],points[k]-points[i])@eq[:3]<0:j,k=k,j
        triangles.append(coal.Triangle(remap[i],remap[j],remap[k]))
    return (coal.Convex(vertices,triangles),collision_pose(np.eye(4)))

def pepper(fit, goal):
    power=fit['power'];taper=fit['taper'];cx,cy,cz=fit['centre_mm'];H=fit['body_height_mm']
    def scale(u):return max(0,1-abs(2*u-1)**power)**(1/power)*(1+taper*(2*u-1))
    rx,ry=np.array(fit['span_at_centre_mm'])/2/scale(cz/H)
    points=np.array([[rx*scale(t)*np.cos(w),ry*scale(t)*np.sin(w),H*t-cz]
                     for w in np.arange(48)*np.pi/24 for t in np.linspace(0,1,31)])
    return solid(goal+points/1000)

def neighbors(folder, goal, top):
    from scipy.ndimage import label
    uv,valid,x,y,h,*_=table_frame(folder)
    y=y+CONFIG['nominal_camera_forward_m']
    m=valid&(h>.012)&(h<.18)&(y>.21)&(y<.65)&(abs(x)<.32)&(np.hypot(x-goal[0],y+goal[1])>.06)
    p=np.column_stack([x[m],-y[m],h[m]+top])
    if not len(p):return {}
    ij=np.floor(p[:,:2]*150).astype(int);ij-=ij.min(0)
    mask=np.zeros(ij.max(0)+1,bool);mask[tuple(ij.T)]=1
    labels,n=label(mask,np.ones((3,3)))
    obs={}
    for i in range(1,n+1):
        cloud=p[labels[tuple(ij.T)]==i]
        if len(cloud)<80:continue
        plane=cloud.copy();plane[:,2]=top
        obs['neighbor_'+str(i)]=solid(np.vstack([cloud,plane]))
    return obs
