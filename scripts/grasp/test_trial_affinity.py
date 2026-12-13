import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from trial_affinity import cpus,prefix,scoped_camera,verify
from feedback_review import inspect
from side_view import trio


class TrialTest(unittest.TestCase):
    def test_roles(self):
        data=dict(control='9',motion='8',camera='6',flow='4,5')
        self.assertEqual(prefix(data,'hardware'),prefix(data,'move'))
        self.assertEqual(prefix(data,'mcp')[-1],'8')
        self.assertEqual(cpus(prefix(data,'ready')[-1]),{4,5})
        with self.assertRaises(KeyError): prefix(data,'other')

    def test_worker(self):
        c=min(os.sched_getaffinity(0))
        proof=verify(dict(control=str(c),motion=str(c),flow=str(c)))
        self.assertEqual(proof['mcp'],[c])

    def test_camera_owner(self):
        before=os.sched_getaffinity(0)
        with self.assertRaises(ValueError):
            with scoped_camera(os.getpid(),{},None):
                self.fail()
        self.assertEqual(before,os.sched_getaffinity(0))

    def test_camera_error_names(self):
        data=json.dumps(dict(cameras=[dict(id=k) for k in ('head','hand_a','hand_b')])).encode()
        from io import BytesIO
        with patch('visual_feedback.urlopen',side_effect=[BytesIO(data),HTTPError('',503,'Offline',{},None)]):
            with self.assertRaisesRegex(ValueError,'head.*503'):trio()

    def test_before_move_gap(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'move-status.jsonl').write_text(json.dumps(dict(state='STANDBY',host_ns=500000000,
                monotonic_ns=500000000,stamp_ns=500000000)))
            (p/'joint-times.csv').write_text('host_ns,monotonic_ns,stamp_ns,names,positions\n'
                '1,1,1,16,16\n340000001,340000001,340000001,16,16\n')
            self.assertEqual(inspect(p,200)['joint_stalls'][0]['gap_ms'],340)
            self.assertNotIn('joint_stalls',inspect(p))
