import unittest
import numpy as np
from finger_depth import closure_check, DepthPair, pad_surfaces
from visual_feedback import held_contact

class FingerDepthTests(unittest.TestCase):
    def test_no_empty_close(self):
        def ready(offset,between=True,consistent=True):
            return closure_check(offset,[0,0,0],.092,.082,0,
                    dict(fit_error_m=.001,consistent=consistent),between)['aligned']
        self.assertTrue(ready([.001,.001,0]))
        for offset in ([0,.063,0],[0,0,.015],[.004,.004,0],[.006,0,0]):
            self.assertFalse(ready(offset))
        self.assertFalse(ready([0,0,0],False))
        self.assertFalse(ready([0,0,0],True,False))

    def test_feedback(self):
        ok=dict(mode='contact',phase='contact',held=True,aborted=None)
        self.assertTrue(held_contact(ok))
        for detail in [dict(held=False),dict(phase='done'),dict(mode='position'),dict(aborted='endpoint')]:
            self.assertFalse(held_contact(ok|detail))

    def test_synthetic_pair(self):
        cam=DepthPair.__new__(DepthPair)
        cam.pads=pad_surfaces()
        cam.axes=np.eye(3)
        cam.intr=np.array([606,606,328,254])
        cam.origin=np.zeros(3)
        p=np.array([.01,0,.56])
        R=np.diag([1,-1,-1])
        pads=cam.visible(p,R,.092)
        fit=cam.register(np.vstack(pads)[::2],p+[.013,-.01,.009],R,.092,.005)
        self.assertTrue(fit['consistent'])
        np.testing.assert_allclose(fit['center'],p,atol=.002)
        with self.assertRaises(ValueError):
            cam.register(pads[0],p,R,.092,.005)

    def test_rigid_update(self):
        from finger_depth import rigid_update
        pts=np.array([[0,0,0],[0,1,0],[1,0,0],[0,0,1]],float)
        rotated=pts@np.array([[0,-1,0],[1,0,0],[0,0,1]])+[1,2,3]
        R,t=rigid_update(pts,rotated)
        np.testing.assert_allclose(pts@R.T+t,rotated,atol=1e-12)
        self.assertAlmostEqual(np.linalg.det(R),1)

    def test_same_image_is_not_a_check(self):
        from pathlib import Path
        from finger_depth import score_pair
        with self.assertRaisesRegex(ValueError,'independent'):
            score_pair(None,Path('.'),None,dict(fit_source=str(Path.cwd())),.005)
