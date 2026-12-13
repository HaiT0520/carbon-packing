import io
import json
import unittest
from pathlib import Path
from wrist_board import board
from wrist_capture import GRID,cv2,np,detect
from wrist_reference import reference
from move_trace import Trace,changes,VECTORS


class WristPrep(unittest.TestCase):
    def test_pattern(self):
        img=np.full((480,640),120,np.uint8)
        img[80:360,120:520]=cv2.resize(board(),(400,280))
        self.assertEqual(detect(img).shape,(40,2))
        self.assertIsNone(detect(np.zeros_like(img)))

    def test_transform(self):
        cfg=json.loads((Path(__file__).resolve().parents[2]/'config/vision/left_wrist_640x480.json').read_text())
        K=np.array(cfg['matrix'])
        D=np.array(cfg['distortion'])
        xyz=np.column_stack(((GRID-[3.5,2])*cfg['grid_width_mm']/9,np.zeros(40)))
        rv=np.array([.15,-.15,0.])
        t=np.array([5.,18.,200.])
        xy=cv2.projectPoints(xyz,rv,t,K,D)[0].reshape(-1,2)
        result=reference(xy,cfg,40.)
        self.assertLess(result['grid_rms_px'],.001)
        self.assertFalse(result['execution_allowed'])
        r=np.array(result['camera_from_tool_R'])
        np.testing.assert_allclose(r@[-.8,.5,57.6]+result['camera_from_tool_t_mm'],t,atol=.001)

    def test_trace(self):
        from move_msgs.msg import MoveStatus
        msg=MoveStatus()
        msg.joint_names=['joint_'+str(i) for i in range(16)]
        for k in VECTORS:
            setattr(msg,k,[0.0]*16)
        trace=Trace('.')
        trace.file=io.StringIO()
        trace.collect(msg)
        self.assertTrue(trace.latest['complete'])
        msg.limit_clamped=5
        msg.tau_model=[float('nan')]+[0.0]*15
        trace.collect(msg)
        self.assertIsNone(trace.failure)
        self.assertFalse(trace.latest['complete'])
        self.assertEqual(list(changes(map(json.loads,trace.file.getvalue().splitlines())))[0]['delta'],5)

    def test_no_gap(self):
        from wrist_local import K,DISTORTION
        cfg=json.loads((Path(__file__).resolve().parents[2]/'config/vision/left_wrist_640x480.json').read_text())
        xyz=np.column_stack(((GRID-[3.5,2])*85/9,np.zeros(40)))
        xy=cv2.projectPoints(xyz,np.zeros(3),np.array([0.,0.,130.]),K,DISTORTION)[0]
        row=reference(xy.reshape(-1,2),cfg,None)
        self.assertNotIn('camera_from_tool_R',row)
        self.assertIsNone(row['gap_mm'])

    def test_local_model(self):
        from wrist_local import fit_local
        from visual_feedback import local_correction
        J=np.array([[-1200.,150.],[140.,-1450.]])
        def example(x,y):
            return [x,y,*(J@[x,y]+[2.,342.])]
        train=[example(0,0),example(.006,0),example(-.006,0),example(0,.006),example(0,-.006)]
        test=[example(.003,.003),example(-.003,-.003),example(.003,-.003)]
        fit=fit_local(train,test,max_step_m=.005,pose_id='synthetic')
        result=local_correction(J@[.003,-.002],fit['pixel_per_m'],.005,.005,
                                residual_bound=fit['residual_m'])
        np.testing.assert_allclose(result['delta_m'],[-.003,.002],atol=1e-8)
        with self.assertRaises(ValueError):
            fit_local(train,train,max_step_m=.005,pose_id='synthetic')
