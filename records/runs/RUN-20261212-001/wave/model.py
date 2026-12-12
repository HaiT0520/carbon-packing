from pathlib import Path
import pinocchio as p,numpy as np, json, math
D=Path(__file__).resolve().parent
urdf=str(D/'display-only.urdf')
projects=Path.home()/'Projects'
share=str(projects/'PrimeLite-VR-TeleopStudio/install-vr/lite_description/share')
srdf=str(projects/'lite_hackthon_repo/lite_ws/src/lite_moveit2/config/lite_000_asm.srdf')
m=p.buildModelFromUrdf(urdf);d=m.createData()
names=list(m.names)[1:]
read=json.loads(sorted(D.glob('passive-*.json'))[-1].read_text())
qraw=np.array([read[n.replace('_passive_joint','')] for n in names])
q0=np.clip(qraw,m.lowerPositionLimit,m.upperPositionLimit)
def frame(name):
 return d.oMf[m.getFrameId('right_'+name+'_link')]
def show(a):
 q=q0.copy();q[9:16]=np.radians(a)
 p.framesForwardKinematics(m,d,q)
 print(a, 'elbow wrist tip',*[np.round(1000*frame(k).translation).astype(int) for k in ['elbow_pitch','wrist_pitch','gripper_tip_middle']], 'finger',frame('gripper_tip_middle').rotation[:,0].round(2))
def geo():
 g=p.buildGeomFromUrdf(m,urdf,p.GeometryType.COLLISION,package_dirs=[share])
 g.addAllCollisionPairs()
 print('pairs',len(g.collisionPairs))
 p.removeCollisionPairs(m,g,srdf)
 print('filtered',len(g.collisionPairs))
 return g
if __name__=='__main__':
 for a in [[0,88,0,0,0,0,0],[-35,50,0,105,0,0,0],[-55,60,-25,118,0,0,0],[-50,65,-10,120,0,0,0],[-50,65,-10,120,0,0,-20],[-50,65,-10,120,0,-20,0]]:show(a)
 g=geo();gd=p.GeometryData(g)
 p.computeCollisions(m,d,g,gd,q0,False)
 for pair,r in zip(g.collisionPairs,gd.collisionResults):
  if r.isCollision():print('initial overlap',*[g.geometryObjects[i].name for i in (pair.first,pair.second)])
