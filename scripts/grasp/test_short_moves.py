import math
import unittest
import numpy as np
from short_moves import next_goal, timing


class ShortMovesTest(unittest.TestCase):
    def test_with_drift(self):
        for near in (True, False):
            p = np.zeros(7)
            goal = np.radians([-95, 9, -81, 78, 85, 3, 26])
            for _ in range(16):
                q, done = next_goal(p, goal, near)
                scale, duration = timing(dict(enumerate(p)),dict(enumerate(q)),.5,near)
                self.assertLessEqual(max(abs(q-p)), math.radians(12 if near else 22))
                self.assertLessEqual(max(abs(q-p))/duration, scale*.5+1e-10)
                if done:
                    np.testing.assert_array_equal(q,goal)
                    break
                p += .92*(q-p)
            else:
                self.fail('No terminal segment')

    def test_invalid(self):
        with self.assertRaises(ValueError):
            next_goal(np.zeros(7), np.full(7,np.nan))
        with self.assertRaises(ValueError):
            timing({'left':0,'right':0},{'left':.1,'right':.41},.5)

    def test_near(self):
        self.assertEqual(timing({'a':0},{'a':.1},.5,True,.10),(.10,2.))
