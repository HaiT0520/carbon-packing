"""Offline regressions: no video device, CAN, ROS or network connections."""
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
import numpy as np

if __package__:
    from . import camera_monitor as cm
else:
    import camera_monitor as cm


class CameraTest(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(id="hand_a", device="/mock/hand-a", format="MJPG",
                        width=640, height=480, fps=15)

    def test_disconnect_is_not_reported_as_ownership(self):
        with patch.object(cm, "identity", return_value=(81, 12)):
            self.assertIn("USB", cm.failure(self.cfg["device"], (81, 10), False))

    def test_confirm_competing_process(self):
        with patch.object(cm, "identity", return_value=1), patch.object(cm.os, "access", return_value=True), \
             patch.object(cm.subprocess, "run") as run:
            run.return_value.stdout = str(cm.os.getpid())
            self.assertNotIn("进程", cm.failure("/mock/video", 1, False))
            run.return_value.stdout = str(cm.os.getpid()+1)
            self.assertIn("另有进程", cm.failure("/mock/video", 1, False))

    def test_recover_and_discard_previous_frame(self):
        cam = cm.Camera(self.cfg)
        stop = cm.threading.Event()
        first = Mock()
        second = Mock()
        first.read.side_effect = [(True, np.zeros((6, 8, 3), dtype=np.uint8)),
                                  RuntimeError("USB 已断开，等待重新识别")]
        def resume():
            self.assertFalse(cam.status()["online"])
            self.assertIsNone(cam.jpeg)
            stop.set()
            return True, np.ones((6, 8, 3), dtype=np.uint8) * 127
        second.read.side_effect = resume
        with patch.object(cm, "STOP", stop), patch.object(stop, "wait", return_value=False), \
             patch.object(cm, "identity", return_value=42), patch.object(cm, "configure"), \
             patch.object(cm.cv2, "VideoCapture", side_effect=[first,second]):
            worker = cam.thread
            worker.start()
            worker.join(1)
            stop.set()
            worker.join(1)
        self.assertFalse(worker.is_alive())
        first.release.assert_called_once()
        second.release.assert_called_once()
        result = cam.status()
        self.assertTrue(result["online"])
        self.assertEqual((result["frames"], result["recoveries"]), (2, 1))

    def test_mapping(self):
        cfg = cm.json.loads((Path(__file__).resolve().parents[1] / "config/cameras.json").read_text())
        cameras = {c["id"]:c for c in cfg}
        for key, title, port in [("hand_a", "右手 A", "1.2.2"), ("hand_b", "左手 B", "1.2.1")]:
            self.assertEqual(cameras[key]["label"], title)
            self.assertIn(":"+port+":", cameras[key]["device"])


if __name__ == "__main__":
    unittest.main()
