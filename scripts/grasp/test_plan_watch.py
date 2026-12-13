"""Offline only. Uses the vendor MCP test fixture (fake clock, no-op publishers)."""
import unittest
from pathlib import Path
import sys

from plan_watch import PlanWatch


def feedback(status, frames):
    return dict(status, downstream=dict(available=True, authorized=True, state="TRACKING",
                active_source="lite_move_controller", saturated_joints=[],
                counters=dict(frames_published=frames)))


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.start = feedback(dict(counters=dict(commands=0), limits=dict(max_duration_s=30)), 5)
        self.watch = PlanWatch(self.start, 0, .2)
        self.ack = dict(armed=True, mode='joints', plan=dict(kind='joint_linear', duration_s=1.8,
                        dof=16, progress=0), counters=dict(commands=1))
        self.watch.acknowledge(self.ack)

    def test_missing_downstream(self):
        with self.assertRaises(ValueError):
            self.watch.observe(self.ack, .03)

    def test_stalled_frames(self):
        self.watch.observe(feedback(self.ack, 5), .12)
        with self.assertRaises(ValueError):
            self.watch.observe(feedback(self.ack, 5), .25)

    def test_no_execution_evidence(self):
        with self.assertRaises(ValueError):
            self.watch.observe(feedback(dict(self.ack, plan=None), 5), .03)

    def test_replaced_command(self):
        with self.assertRaises(ValueError):
            self.watch.observe(feedback(dict(self.ack, counters=dict(commands=2)), 6), .03)

    def test_stale_even_if_next_frame_arrives(self):
        with self.assertRaises(ValueError):
            self.watch.observe(feedback(self.ack, 6), .35)

    def test_vendor_receipt(self):
        base = Path.home() / 'Projects/lite_hackthon_repo/lite_ws/src/lite_mcp_server'
        sys.path.insert(0, str(base))
        from tests.test_tools import joint_runtime, _snap, tools
        runtime = joint_runtime()
        runtime.state_provider = type('P', (), {'joint_state': lambda self: _snap([0.] * 16)})()
        runtime.session.arm(confirm=True)
        watch = PlanWatch(feedback(runtime.status(), 5), 0, .2)
        result = tools.move_joints_linear(runtime, named={'left_shoulder_pitch': .04,
                                         'left_elbow_pitch': -.07}, duration_s=1.8, speed_scale=.15)
        self.assertTrue(result['ok'])
        self.assertNotIn('downstream', result['status'])
        watch.acknowledge(result['status'])
        for i in range(1, 66):
            runtime.run_ticks(1, advance=1/30)
            status = tools.get_status(runtime)['status']
            self.assertIn('downstream', status)
            watch.observe(feedback(status, 5+i), i/30)
            if watch.complete:
                break
        self.assertTrue(watch.complete)
        self.assertEqual(status['counters']['commands'], 1)
        runtime.session.stop()


if __name__ == "__main__":
    unittest.main()
