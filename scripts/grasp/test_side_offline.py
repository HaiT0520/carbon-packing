import csv
import io
import json
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path

import cv2
import numpy as np
from side_view import check_trio,intersect_rays
from visual_feedback import yellow
from feedback_review import inspect,gap_context,publisher_review,delivery_breakdown,stalls
from move_trace import Trace


class SideOfflineTest(unittest.TestCase):
    def setUp(self):
        self.f={k:np.zeros((480,640,3),np.uint8) for k in ('head','hand_a','hand_b')}
        for img in self.f.values():
            cv2.circle(img,(270,210),32,(0,225,255),-1)
        self.ref=self.f['hand_a'].copy()
        self.counts=dict.fromkeys(self.f,12)
        self.ages=dict.fromkeys(self.f,40)
        self.previous=dict.fromkeys(self.f,11)

    def read(self,primary='left',base=True):
        return check_trio(self.f,self.counts,self.ages,self.previous,.25,primary,
                          self.ref if base else None,yellow(self.ref))

    def test_two_assignments(self):
        self.assertEqual(self.read()['action'],'primary_not_located')
        cv2.rectangle(self.f['hand_a'],(370,140),(392,161),(0,0,240),-1)
        self.assertEqual(self.read()['action'],'compare_depth')
        self.assertFalse(self.read()['execution_allowed'])
        self.assertEqual(self.read('right')['action'],'primary_not_located')
        self.assertEqual(self.read(base=False)['action'],'need_side_reference')
        self.f['hand_a'],self.f['hand_b']=self.f['hand_b'],self.f['hand_a']
        self.assertEqual(self.read('right')['action'],'compare_depth')

    def test_bad_frames(self):
        self.ages['hand_a']=280
        self.assertEqual(self.read()['camera'],'hand_a')
        self.ages['hand_a']=15
        self.counts['head']=11
        self.assertEqual(self.read()['action'],'reacquire')
        self.counts['head']=12
        del self.f['hand_b']
        self.assertEqual(self.read()['camera'],'hand_b')

    def test_intersection(self):
        o=np.array([[0,0,1],[-.25,0,.58],[.1,-.32,.63]])
        p=np.array([.013,-.435,.433])
        result=intersect_rays(o,p-o)
        np.testing.assert_allclose(result['point_m'],p)
        self.assertFalse(result['execution_allowed'])
        with self.assertRaises(ValueError):intersect_rays(o,o-p)
        with self.assertRaises(ValueError):intersect_rays(o,np.ones_like(o))

    def test_joint_timing_without_ros(self):
        t=Trace('.')
        t.joints=io.StringIO()
        t.joint_clock(SimpleNamespace(header=SimpleNamespace(stamp=SimpleNamespace(sec=1,nanosec=22)),
                                      name=['x'],position=[0.]),dict(source_timestamp=30,
                                      received_timestamp=33,publication_sequence_number=7))
        self.assertIsNone(t.failure)
        self.assertEqual(next(csv.reader(t.joints.getvalue().splitlines()))[-6:],
                         ['1000000022','30','33','7','1','1'])

    def test_no_invented_source(self):
        with tempfile.TemporaryDirectory() as f:
            root=Path(f)
            rows=[dict(state=s,detail='test',host_ns=n,stamp_ns=n,monotonic_ns=n)
                  for n,s in [(1,'STANDBY'),(501000001,'FAULT'),(2000000000,'FAULT')]]
            (root/'move-status.jsonl').write_text('\n'.join(map(json.dumps,rows)))
            r=inspect(root)
            self.assertEqual(r['move_status']['max_gap_ms'],501)
            self.assertIsNone(r['joint_times'])
            (root/'joint-times.csv').write_text('host_ns,monotonic_ns,stamp_ns,names,positions\n'
                    '100,100,10,16,16\n10000100,10000100,10000010,16,16\n')
            r=inspect(root)
            self.assertEqual(r['joint_times']['arrival']['max_gap_ms'],10)

    def test_recovery_stamp_after_fault(self):
        rows=[dict(host_ns=h*10**6,monotonic_ns=h*10**6,stamp_ns=t*10**6)
              for h,t in [(10,10),(346,20),(354,351)]]
        old,new=gap_context(rows,348*10**6)
        self.assertEqual((old['arrival_gap_ms'],old['stamp_age_ms']),(336,326))
        self.assertEqual((new['stamp_gap_ms'],new['relative_ms']),(331,6))
        self.assertIsNone(gap_context(rows,9*10**6))
        self.assertEqual(len(gap_context(rows[:-1],348*10**6)),1)

    def test_distinct_publishers_same_name(self):
        with tempfile.TemporaryDirectory() as f:
            path=Path(f)/'publishers.jsonl'
            self.assertIsNone(publisher_review(path))
            def entry(ids):
                return json.dumps(dict(publishers=[dict(node='/js',gid=i) for i in ids]))
            path.write_text('\n'.join(map(entry,['a','b','ba','ab',''])))
            report=publisher_review(path)
            self.assertEqual(report['peak_discovered'],2)
            self.assertEqual(len(report['changes']),4)

    def test_delivery_timing(self):
        def row(t,h,s,r,seq):
            return dict(host_ns=t*10**6,monotonic_ns=t*10**6,stamp_ns=h*10**6,
                        dds_send_ns=s*10**6,dds_receive_ns=r*10**6,sequence=seq)
        a,b,c=row(10,9,9,10,6),row(346,19,344,345,7),row(351,350,350,350,8)
        event,=stalls([a,b,c],200)
        self.assertEqual(event['samples'][0]['delivery'],
                         dict(header_to_dds_ms=325,dds_to_reader_ms=1,reader_to_callback_ms=1))
        self.assertEqual(event['samples'][1]['sequence_delta'],1)
        self.assertIsNone(delivery_breakdown(row(10,9,12,13,1)))
        self.assertIsNone(delivery_breakdown(dict(host_ns=22,stamp_ns=1)))
        self.assertEqual(stalls([a,b],336),[])
