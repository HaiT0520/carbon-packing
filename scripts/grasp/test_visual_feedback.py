import unittest
from dataclasses import replace
import numpy as np
import cv2
from short_moves import timing
from visual_feedback import Observation, Supervisor, camera_decision, local_correction, jaw_view, yellow


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.feedback=Observation('edge',1,.03,.2,np.array([.12,.03,.1]),np.zeros(3),
                                  .092,.081,{},True,True)
        self.controller=Supervisor()
        head=np.zeros((480,640,3),np.uint8)
        cv2.circle(head,(310,380),32,(0,225,255),-1)
        wrist=np.zeros_like(head)
        cv2.rectangle(wrist,(15,310),(203,380),(0,0,210),-1)
        cv2.rectangle(wrist,(419,310),(595,380),(0,0,210),-1)
        cv2.circle(wrist,(311,346),32,(0,225,255),-1)
        self.frames={'head':head,'hand_b':wrist}
        self.cal=dict(reference_px=[0,346],pixel_per_m=[[-1000,0],[0,1100]],
                      max_step_m=.004,residual_m=.001)
        self.held=dict(mode='contact',phase='contact',held=True,aborted=None)
        self.opened=dict(mode='position',phase='done',held=False,aborted=None)

    def step(self,n,stage,tip,cal=None,**evidence):
        o=replace(self.feedback,stage=stage,frame=n,measured_tip=np.array(tip),**evidence)
        return camera_decision(self.controller,o,self.frames,dict(head=n,hand_b=n),
                               dict(head=45,hand_b=42),yellow(self.frames['head']),6,cal)

    def test_sequence(self):
        self.assertEqual(self.step(1,'edge',[.1,.03,.1])['action'],'review_near')
        depth=dict(wrist={'depth_verified':True})
        self.assertEqual(self.step(2,'center',[0,0,.055],self.cal,**depth)['action'],'verified_descent')
        self.assertEqual(self.step(3,'descend',[0,0,.035],self.cal,**depth)['action'],'continue_descent')
        self.assertEqual(self.step(4,'descend',[0,0,0],self.cal,**depth)['action'],'verify_contact')
        for n,(stage,extra,action) in enumerate([
            ('contact',dict(gripper=self.held,object_in_grasp=True),'verify_lift'),
            ('lift',dict(gripper=self.held,lifted=True),'verify_replace'),
            ('replace',dict(gripper=self.held,placed=True),'verify_release'),
            ('release',dict(gripper=self.opened,released=True),'recheck_return'),
            ('retreat',dict(gripper=self.opened,released=True),'end')],5):
            self.assertEqual(self.step(n,stage,[0,0,0],**extra)['action'],action)

    def test_missing_depth(self):
        self.controller.stage='descend'
        self.assertEqual(self.step(1,'descend',[0,0,0],self.cal)['action'],'verify_height')

    def test_no_calibration(self):
        self.controller.stage='center'
        self.assertEqual(self.step(1,'center',[0,0,.05])['action'],'need_calibrated_correction')

    def test_repeat(self):
        self.step(1,'edge',[.1,.1,.1])
        self.assertEqual(self.step(1,'center',[0,0,.05])['action'],'reject_feedback')

    def test_bad_feedback(self):
        for change in (dict(age_s=.4),dict(path_verified=False),dict(measured_tip=np.full(3,np.nan))):
            self.assertEqual(Supervisor().decide(replace(self.feedback,**change)),'reject_feedback')

    def test_occlusion_is_evidence_only(self):
        from visual_feedback import head_evidence
        head=self.frames['head']
        ref=yellow(head)
        cv2.rectangle(head,(278,379),(310,412),(0,0,210),-1)
        info=head_evidence(head,ref,yellow(head))
        self.assertGreater(info['red_pixels_in_reference_box'],0)
        self.assertGreater(info['shift_px'],6)
        result=camera_decision(self.controller,self.feedback,self.frames,
                               dict(head=1,hand_b=1),dict(head=10,hand_b=15),ref,6)
        self.assertEqual(result['action'],'refresh_scene')
        self.assertFalse(result['execution_allowed'])
        self.assertIsNone(head_evidence(head,ref,None))

    def test_lost(self):
        self.controller.stage='center'
        self.frames['hand_b'][:]=0
        self.assertEqual(self.step(1,'center',[0,0,.05],self.cal)['action'],'reobserve_above')

    def test_ambiguous(self):
        cv2.circle(self.frames['hand_b'],(150,250),26,(0,225,255),-1)
        self.assertEqual(jaw_view(self.frames['hand_b'])['state'],'lost_or_ambiguous')

    def test_correction(self):
        self.controller.stage='center'
        self.cal['reference_px']=[30,346]
        result=self.step(1,'center',[0,0,.055],self.cal)
        self.assertFalse(result['execution_allowed'])
        np.testing.assert_allclose(result['correction']['delta_m'],[-.004,0])
        with self.assertRaises(ValueError):
            local_correction([2,2],[[0,0],[1,1]],.005,.004,residual_bound=.001)

    def test_grip_loss(self):
        self.controller.stage='lift'
        self.assertEqual(self.step(1,'lift',[0,0,.015],lifted=True)['action'],'missing_grasp_evidence')

    def test_speed(self):
        self.assertEqual(timing({'j':0},{'j':.1},.5,visual=True)[0],.28)
        self.assertEqual(timing({'j':0},{'j':.1},.5,near=True,visual=True)[0],.16)

    def test_before_target_crossing(self):
        from visual_feedback import review_boundary
        self.frames['hand_b'][:]=0
        class LinearArm:
            def fk(self,q):
                f=np.eye(4)[None]
                f[0,:3,3]=[q[0],.03,.1]
                return f
        data=review_boundary(self.controller,self.feedback,LinearArm(),
                             np.array([.04]+[0.]*6),np.array([-.1]+[0.]*6),
                             lambda q,gap:np.zeros(7),yellow(self.frames['head']),6,
                             snapshot=(self.frames,dict(head=1,hand_b=1),dict(head=0,hand_b=0)))
        self.assertEqual(data['action'],'shorten_and_recheck')
        self.assertTrue(0<data['fraction']<1)
        self.assertFalse(data['execution_allowed'])

    def test_wrong_wrist_pose(self):
        self.controller.stage='center'
        cfg=self.cal | dict(coordinates='rectified_wrist_B',pose_id='height_A')
        result=self.step(1,'center',[0,0,.05],cfg,pose_id='height_B')
        self.assertEqual(result['action'],'calibration_pose_mismatch')
        self.assertFalse(result['execution_allowed'])

    def test_contact_alone_does_not_lift(self):
        self.controller.stage='contact'
        result=self.step(1,'contact',[0,0,0],gripper=self.held)
        self.assertEqual(result['action'],'missing_grasp_evidence')

    def test_fore_aft_error(self):
        self.controller.stage='descend'
        out=self.step(1,'descend',[0,.096,0],self.cal,wrist=dict(depth_verified=True))
        self.assertEqual(out['action'],'recenter_in_plane')

    def test_stem_corroborates_without_permitting_descent(self):
        head=self.frames['head']
        cv2.circle(head,(310,370),6,(0,190,0),-1)
        ref=yellow(head)
        cv2.rectangle(head,(281,387),(319,411),(0,0,210),-1)
        result=camera_decision(self.controller,self.feedback,self.frames,
                 dict(head=1,hand_b=1),dict(head=10,hand_b=15),ref,6)
        self.assertTrue(result['head_ok'])
        self.assertEqual(result['action'],'review_near')
        self.assertFalse(result['execution_allowed'])
