"""No hardware, ROS or network access."""
import unittest
from standby import FIRST_FRAME, wait_feedback

names = [str(i) for i in range(16)]
def frame(t, age=.01):
    return dict(ok=True, joints={k:dict(position=.1) for k in names}, stamp_s=t, age_s=age)
missing = dict(ok=False, reason=FIRST_FRAME)


class Check(unittest.TestCase):
    def run_sequence(self, frames):
        self.now = 0.
        self.commands = []
        class API:
            timeout = 15.
            def call(_, cmd, args):
                self.commands.append(cmd)
                return frames.pop(0) if frames else missing
        api = API()
        def step(dt): self.now += dt
        try:
            return wait_feedback(api, lambda:None, names, .25, clock=lambda:self.now, sleep=step)
        finally:
            self.assertEqual(api.timeout, 15.)
            self.assertEqual(set(self.commands), {'get_joint_state'})

    def test_first_frame_late(self):
        self.assertEqual(self.run_sequence([missing, missing, frame(11), frame(11), frame(12)]), 12)
    def test_never_arrives(self):
        with self.assertRaises(TimeoutError): self.run_sequence([])
    def test_real_fault(self):
        with self.assertRaises(ValueError): self.run_sequence([dict(ok=False,reason='FAULT')])
        self.assertEqual(len(self.commands),1)
    def test_loss_after_first_frame(self):
        with self.assertRaises(ValueError): self.run_sequence([frame(1), missing, frame(2)])
    def test_stale(self):
        with self.assertRaises(ValueError): self.run_sequence([frame(1,.3)])
    def test_incomplete(self):
        x = frame(1)
        x['joints'].pop('3')
        with self.assertRaises(ValueError): self.run_sequence([x])
    def test_backwards(self):
        with self.assertRaises(ValueError): self.run_sequence([frame(2), frame(1)])


if __name__ == '__main__':
    unittest.main()
