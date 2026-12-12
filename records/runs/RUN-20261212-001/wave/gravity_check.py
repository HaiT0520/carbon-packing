from preview import *
import yaml
gravity=yaml.safe_load((projects/'PrimeLite-VR-TeleopStudio/dependencies/lite_motor_controller/lite_controller/config/gravity/inertia_params.yaml').read_text())
def energy(q):
 p.forwardKinematics(m,d,q)
 e=0.
 for i,n in enumerate(names,1):
  c=gravity['links'][n]
  pose=d.oMi[i]
  e+=(c['mass'] or 0)*pose.translation[2]+pose.rotation[2].dot(c['first_moment'])
 return e*9.81
def static(q):
 return np.array([(energy(q+h)-energy(q-h))/2e-5+gravity['offsets_nm'][n] for n,h in zip(names[9:16],np.eye(18)[9:16]*1.e-5)])
for t in [0,2.,2.5,3.,3.5,4.,4.5,5.,5.5,6.,7.,8.,9.,10.,11.]:
 print(t,static(pose(t)).round(2))
