"""Local visualization only. Closing RViz ends the publishers."""
from pathlib import Path
import subprocess as sp, sys, time, os,signal
D=Path(__file__).resolve().parent
assert os.environ.get('ROS_DOMAIN_ID')=='91' and os.environ['ROS_AUTOMATIC_DISCOVERY_RANGE']=='LOCALHOST'
assert 'ros2_control' not in (D/'display-only.urdf').read_text()
procs=[]
def spawn(args):
 procs.append(sp.Popen(args))
def stop(*_): raise KeyboardInterrupt
signal.signal(signal.SIGTERM,stop)
try:
 spawn(['/opt/ros/jazzy/lib/robot_state_publisher/robot_state_publisher',str(D/'display-only.urdf'),'--ros-args','-r','joint_states:=/wave_preview/joint_states','-r','__node:=wave_display_model'])
 spawn([sys.executable,str(D/'preview.py'),'--display'])
 spawn(['/opt/ros/jazzy/lib/rviz2/rviz2','-d',str(D/'Right-wave-SIMULATION.rviz')])
 print([x.pid for x in procs],flush=True)
 while all(proc.poll() is None for proc in procs):time.sleep(.4)
except KeyboardInterrupt:pass
finally:
 for proc in procs:
  if proc.poll() is None:proc.send_signal(signal.SIGINT)
 for proc in procs:
  try:proc.wait(timeout=4)
  except sp.TimeoutExpired:proc.terminate()
