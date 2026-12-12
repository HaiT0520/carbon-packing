"""Display-only Pinocchio trajectory. No CAN, controller or command interfaces."""
from model import *
import time,os
def blend(x):
 x=np.clip(x,0,1)
 return x**3*(10+x*(-15+6*x))
def pose(t):
 # Lift, wave with a smooth envelope twice and settle, lower in reverse.
 out=q0.copy()
 u=min(t-1.,19.-t)
 base=np.radians([-41.,46.,-42.,107.,-47.,1.,5.])
 U=blend((u-np.array([.25,0,.45,.45,1.,1.,1.]))/np.array([5.,4.,4.9,5.45,4.9,4.9,4.9]))
 out[9:16]+=U*(base-out[9:16])
 w=(t-7.1)/5.8
 if 0<w<1:
  phase=math.sin(4*math.pi*w)*blend(min(w,1-w)/.11)
  out[9:16]+=phase*np.radians([0,0,5,0,0,0,17])
 return out
def verify():
 g=geo();gd=p.GeometryData(g)
 step=.01
 ts=np.arange(2001)*step
 Q=np.array([pose(t) for t in ts])
 assert np.all(Q>=m.lowerPositionLimit) and np.all(Q<=m.upperPositionLimit)
 assert np.array_equal(Q[0],Q[-1])
 assert np.all(Q[:,:9]==q0[:9]) and np.all(Q[:,16:]==q0[16:])
 vel=np.max(abs(np.diff(Q,axis=0)/step),axis=0)
 assert np.all(vel<=m.velocityLimit)
 print('max joint speeds rad/s',vel.round(3))
 near={}; hits={};tips=[]
 for t,q in zip(ts,Q):
  p.framesForwardKinematics(m,d,q)
  tips.append(frame('gripper_tip_middle').translation.copy())
  p.updateGeometryPlacements(m,d,g,gd)
  p.computeDistances(g,gd)
  for pair,r in zip(g.collisionPairs,gd.distanceResults):
   k=(g.geometryObjects[pair.first].name,g.geometryObjects[pair.second].name)
   if not any('right_' in x for x in k):continue
   if r.min_distance<.00001:hits.setdefault(k,[]).append(t)
   if k not in near or r.min_distance<near[k][0]:near[k]=(r.min_distance,float(t))
 for k,v in hits.items():print('hit',k,min(v),max(v))
 print('closest pairs',sorted(near.items(),key=lambda x:x[1])[:5])
 print('tip speed m/s',np.linalg.norm(np.diff(tips,axis=0)/step,axis=1).max())
 print('tip bounds m',np.min(tips,axis=0),np.max(tips,axis=0))
 assert not hits
 print('verified',len(ts))
def play():
 import rclpy
 from sensor_msgs.msg import JointState
 assert os.environ.get("ROS_DOMAIN_ID")=='91' and os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE")=='LOCALHOST'
 rclpy.init()
 node=rclpy.create_node('display_only_wave')
 pub=node.create_publisher(JointState,'/wave_preview/joint_states',2)
 msg=JointState()
 indices=[i for i,s in enumerate(names) if 'passive' not in s]
 msg.name=[names[i] for i in indices]
 t0=time.monotonic()
 try:
  while rclpy.ok():
   msg.header.stamp=node.get_clock().now().to_msg()
   msg.position=pose((time.monotonic()-t0)%20)[indices].tolist()
   pub.publish(msg)
   time.sleep(.016)
 except KeyboardInterrupt:pass
if __name__=='__main__':
 import sys
 if sys.argv[1:]==['--display']:play()
 else: verify()
