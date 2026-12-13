import unittest
import numpy as np
from scipy.spatial.transform import Rotation
from side_view import roles,follow,project_wrist,side_evidence
import cv2


class MockArm:
    camera=np.eye(4)
    def fk(self,q):
        f=np.tile(np.eye(4),(8,1,1))
        f[6,:3,:3]=Rotation.from_rotvec(q[-3:]).as_matrix()
        return f


class SideTest(unittest.TestCase):
    def test_distance_and_feasibility(self):
        tips={'left':[0,0,.2],'right':[1,0,.2]}
        for target,allowed,winner in [([.1,0,.4],[True,True],'left'),([.8,0,.4],[True,True],'right'),
                                      ([.1,0,.4],[False,True],'right'),([.1,0,.4],[False,False],None)]:
            out=roles(tips,target,dict(zip(tips,allowed)))
            self.assertEqual(out['primary'],winner)
            self.assertFalse(out['execution_allowed'])

    def test_mount_tilt_and_behind(self):
        a=MockArm()
        a.camera=np.eye(4)
        a.camera[:3,:3]=Rotation.from_euler('x',15,degrees=True).as_matrix()
        uv=project_wrist(a,np.zeros(7),[0,0,1])
        self.assertGreater(uv[0,1],300)
        with self.assertRaises(ValueError):project_wrist(a,np.zeros(7),[0,0,-1])

    def test_hold_or_follow(self):
        q=np.zeros(7);b=np.array([-np.ones(7),np.ones(7)])
        args=(MockArm(),q,[0,0,1],[.05,0,1])
        self.assertIsNone(follow(*args,None,b))
        self.assertIsNone(follow(*args,{'center':[300,160]},b))
        v=follow(*args,{'center':[550,160]},b)
        np.testing.assert_array_equal(v[:4],q[:4])
        self.assertLessEqual(np.max(abs(v)),np.radians(4))
        self.assertGreater(v[5],0)

    def test_static_and_self_red(self):
        base=np.zeros((480,640,3),np.uint8)
        cv2.circle(base,(256,200),40,(0,225,255),-1)
        cv2.circle(base,(410,100),30,(0,0,255),-1)
        moved=base.copy()
        cv2.circle(moved,(265,385),25,(0,0,255),-1)
        self.assertFalse(side_evidence(moved,base)['red_candidates'])
        cv2.circle(moved,(178,110),15,(0,0,255),-1)
        self.assertEqual(len(side_evidence(moved,base)['red_candidates']),1)
