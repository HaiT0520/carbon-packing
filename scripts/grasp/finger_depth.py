"""Local 3-D observations of the open left fingers. No control interface."""
import numpy as np
import cv2
from scipy.spatial import cKDTree
from elbow import MODEL, MESHES, ET, transform, apply
from table import project, table_frame, CONFIG


def pad_surfaces():
    """Sample the finger surfaces ahead of the carriers in the tip frame."""
    root=ET.parse(MODEL)
    tip=transform(root.find('joint[@name="left_gripper_tip_middle_joint"]'))
    rng=np.random.default_rng(16)
    result=[]
    for name in ('left_gripper','left_gripper_passive_joint'):
        j=root.find(f'joint[@name="{name}"]')
        link=j.find('child').get('link')
        visual=root.find(f'link[@name="{link}"]/visual')
        file=MESHES/visual.find('geometry/mesh').get('filename').split('/')[-1]
        v=np.fromfile(file,dtype=[('n','3f'),('v','(3,3)f'),('a','u2')],offset=84)['v'].astype(float)
        v=apply(np.linalg.inv(tip)@transform(j)@transform(visual),v)
        v=v[np.max(v[:,:,2],axis=1)>-.04]
        area=np.linalg.norm(np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0]),axis=1)
        tri=v[rng.choice(len(v),25000,p=area/area.sum())]
        sample=np.einsum('ni,nij->nj',rng.dirichlet(np.ones(3),len(tri)),tri)
        result.append(sample[sample[:,2]>-.037])
    return result


class DepthPair:
    def __init__(self,folder):
        *_,n,drop,forward,left=table_frame(folder)
        self.axes=np.column_stack([left,-forward,-n])
        self.origin=np.array([0,-CONFIG['nominal_camera_forward_m'],CONFIG['nominal_camera_height_m']])
        self.top=self.origin[2]-drop
        self.intr=np.fromstring((folder/'calib.txt').read_text().splitlines()[1].split(' Inverse')[0],sep=' ')[:4]
        self.pads=pad_surfaces()

    def visible(self,tip,rotation,gap):
        clouds=[]
        for sign,pad in zip((1,-1),self.pads):
            world=(pad+[sign*gap/2,0,0])@rotation.T+tip
            eye=(world-self.origin)@self.axes.T
            uv=np.rint(eye[:,:2]/eye[:,2:]*self.intr[:2]+self.intr[2:]).astype(int)
            z=eye[:,2]
            idx=np.lexsort((z,uv[:,0]+uv[:,1]*640))
            uv=uv[idx]
            front=np.r_[True,np.any(uv[1:]!=uv[:-1],axis=1)]
            clouds.append(world[idx[front]])
        return clouds

    def points(self,folder,im):
        p,uv,valid=project(folder)
        world=p@self.axes+self.origin
        h,s,v=cv2.split(cv2.cvtColor(im,cv2.COLOR_BGR2HSV))
        red=((h<10)|(h>169))&(s>90)&(v>65)
        u,b=np.moveaxis(np.rint(uv).astype(int),-1,0)
        keep=valid&(u>=0)&(u<640)&(b>=0)&(b<480)&(world[:,:,2]>self.top)
        keep[keep]=red[b[keep],u[keep]]
        return world[keep]

    def register(self,cloud,prior,rotation,gap,room):
        """Estimate translation only. Repeat independently for each jaw, report disagreement."""
        if not np.isfinite([gap,room]).all() or room<=0 or gap<=0:
            raise ValueError('No free space')
        p=cloud[np.linalg.norm(cloud-prior,axis=1)<.14]
        if not len(p):
            raise ValueError('Missing red surfaces')
        tree=cKDTree(p)
        surfaces=self.visible(prior,rotation,gap)
        def step(pts,initial):
            delta=initial.copy()
            for i in range(25):
                distance,match=tree.query(pts+delta)
                good=distance<=np.median(distance)+room
                update=np.mean(p[match[good]]-pts[good]-delta,axis=0)
                delta+=update
                if np.linalg.norm(update)<.00005:break
            return delta
        # Use multiple initial translations so the carrier cannot attract a single pad.
        both=np.vstack(surfaces)
        if min(map(len,surfaces))<3:raise ValueError('No visible finger geometry')
        samples=both[::5]
        offsets=np.array(np.meshgrid(*([np.arange(-.030,.031,.015)]*3))).reshape(3,-1).T
        dist=tree.query(samples[None]+offsets[:,None])[0]
        score=np.median(dist,axis=1)+np.mean(np.minimum(dist,.025),axis=1)
        coarse=offsets[np.argmin(score)]
        fine=np.array(np.meshgrid(*([np.arange(-.010,.011,.005)]*3))).reshape(3,-1).T+coarse
        dist=tree.query(samples[None]+fine[:,None])[0]
        start=fine[np.argmin(np.median(dist,axis=1)+np.mean(np.minimum(dist,.025),axis=1))]
        delta=step(both,start)
        parts=[step(s,delta) for s in surfaces]
        for s in surfaces:
            distances,match=tree.query(s+delta)
            if len(np.unique(match[distances<room]))<3:
                raise ValueError("No two-pad support at the same pose")
        residual=[]
        for s,shift in zip(surfaces,parts):
            errors,indices=tree.query(s+shift)
            if len(np.unique(indices[errors<room]))<3:
                raise ValueError('Missing independent finger support')
            residual.append(float(np.median(errors)))
        separation=float(np.linalg.norm(parts[0]-parts[1]))
        bound=max(residual)+separation/2
        return dict(center=(prior+np.mean(parts,axis=0)).tolist(),
                    residual_m=residual,disagreement_m=separation,fit_error_m=bound,
                    consistent=bool(bound<room),execution_allowed=False)


def closure_check(center, goal, gap, width, height_offset, observation, between):
    """Independent lateral, fore/aft and height checks at the grasp plane in metres."""
    error=np.asarray(center)-np.asarray(goal)-[0,0,height_offset]
    room=(gap-width)/2
    noise=observation['fit_error_m']
    if (error.shape!=(3,) or not np.isfinite([room,noise,*error]).all()
            or noise<0 or width<=0 or room<=0):
        raise ValueError('Invalid relative observation')
    within=bool(np.linalg.norm(error[:2])+noise<=room and abs(error[2])+noise<=room)
    return dict(error_mm=(1000*error).round(2).tolist(),room_mm=round(room*1000,2),
                aligned=bool(within and observation['consistent'] and between),
                execution_allowed=False)


def depth_visibility(camera, folder):
    """Exclude missing pixels and foreground over one pad thickness nearer.

    This is an observation mask only. It never removes a collision obstacle.
    """
    p,uv,valid=project(folder)
    if not valid.any():
        raise ValueError('No valid depth')
    tree=cKDTree(uv[valid])
    z=p[valid,2]
    def visible(surface):
        eye=(surface-camera.origin)@camera.axes.T
        xy=eye[:,:2]/eye[:,2:]*camera.intr[:2]+camera.intr[2:]
        distance,idx=tree.query(xy)
        return surface[(distance<2)&(z[idx]>=eye[:,2]-.020)]
    return visible


def rigid_update(source, target):
    """Least-squares rigid update with reflection excluded."""
    a,b=source.mean(0),target.mean(0)
    u,s,v=np.linalg.svd((source-a).T@(target-b))
    if s[1]<=0:
        raise ValueError('Degenerate finger support')
    turn=v.T@np.diag([1.,1.,np.linalg.det(v.T@u.T)])@u.T
    return turn,b-turn@a


def refine_pair(camera, folder, cloud, seed, rotation, gap, room):
    """Fit orientation and translation from a coarse open-pair registration.

    Return a candidate only. Score it against another stationary depth burst
    with score_pair before using it for any new offline geometry check.
    """
    x=np.asarray(seed,float)
    mat=np.asarray(rotation,float)
    if not np.isfinite([gap,room]).all() or not 0<room<gap/2:
        raise ValueError('Invalid geometry')
    tree=cKDTree(cloud)
    if tree.n<6:
        raise ValueError('Missing finger observations')
    visible=depth_visibility(camera,folder)
    for mask,passes,steps in ((lambda s:s,3,38),(visible,4,15)):
        for _ in range(passes):
            pads=[mask(s) for s in camera.visible(x,mat,gap)]
            if min(map(len,pads))<3:
                raise ValueError('Finger occluded')
            source=np.vstack(pads)
            for _ in range(steps):
                distances,idx=tree.query(source)
                keep=distances<=np.median(distances)+room
                turn,shift=rigid_update(source[keep],cloud[idx[keep]])
                x=turn@x+shift
                mat=turn@mat
                source=source@turn.T+shift
    return dict(center=x.tolist(),rotation=mat.tolist(),gap_m=gap,
                fit_source=str(folder.resolve()),execution_allowed=False)


def score_pair(camera, folder, cloud, pose, room):
    """Measure two independent pad residuals without refitting the shared pose."""
    if str(folder.resolve())==pose['fit_source']:
        raise ValueError('Use an independent capture at the same pose')
    if not np.isfinite(room) or not 0<room<pose['gap_m']/2:
        raise ValueError('No clearance')
    visible=depth_visibility(camera,folder)
    tree=cKDTree(cloud)
    shifts,medians,coverage,indices=[],[],[],[]
    for raw in camera.visible(np.asarray(pose['center']),np.asarray(pose['rotation']),pose['gap_m']):
        points=visible(raw)
        distance,idx=tree.query(points)
        ids=set(idx[distance<room])
        if len(ids)<3:
            raise ValueError('Insufficient independent pad depth')
        indices.append(ids)
        coverage.append([len(points),len(raw)])
        medians.append(float(np.median(distance)))
        delta=np.zeros(3)
        for _ in range(25):
            d,match=tree.query(points+delta)
            keep=d<=np.median(d)+room
            delta=np.mean(cloud[match[keep]]-points[keep],axis=0)
        shifts.append(delta)
    if indices[0]&indices[1]:
        raise ValueError('Ambiguous two-pad correspondence')
    disagreement=float(np.linalg.norm(shifts[0]-shifts[1]))
    error=max(medians)+disagreement/2
    return dict(visible_and_total=coverage,residual_m=medians,disagreement_m=disagreement,
                fit_error_m=error,consistent=bool(error<room),execution_allowed=False)
