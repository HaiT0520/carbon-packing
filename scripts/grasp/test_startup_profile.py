"""No ROS or hardware calls."""
import unittest
from types import SimpleNamespace
from startup_profile import query


class DiscoveryTest(unittest.TestCase):
    def simulate(self, ready_s, response_s=0., fault_s=None):
        self.t = 0.
        self.calls = 0
        def spin(dt):
            self.t += dt
        def guard():
            if fault_s is not None and self.t >= fault_s:
                raise RuntimeError('FAULT')
        def send(req):
            self.calls += 1
            t = self.t
            return SimpleNamespace(done=lambda:self.t >= t+response_s, result=lambda:req)
        service = SimpleNamespace(service_is_ready=lambda:self.t >= ready_s, call_async=send)
        return query(service, 'profile', spin, guard, clock=lambda:self.t)

    def test_late_service(self):
        self.assertEqual(self.simulate(2.593,.01),'profile')
        self.assertEqual(self.calls,1)

    def test_no_service(self):
        with self.assertRaises(TimeoutError):
            self.simulate(8.)
        self.assertAlmostEqual(self.t,5.)
        self.assertEqual(self.calls,0)

    def test_response_timeout_not_extended(self):
        with self.assertRaises(TimeoutError):
            self.simulate(0.,2.5)
        self.assertAlmostEqual(self.t,2.)
        self.assertEqual(self.calls,1)

    def test_fault_during_discovery_or_reply(self):
        for ready,calls in [(3.,0),(0.,1)]:
            with self.assertRaisesRegex(RuntimeError,'FAULT'):
                self.simulate(ready,1.,.32)
            self.assertLess(self.t,.38)
            self.assertEqual(self.calls,calls)
