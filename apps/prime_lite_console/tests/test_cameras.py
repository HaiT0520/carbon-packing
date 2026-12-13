import io
import threading
import time

import pytest
from PyQt5.QtCore import QBuffer, QIODevice, Qt
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QWidget
from console.cameras import Cameras, Feed, IDS, stream
from console.vendor_stack import Stack


def test_stream(app):
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    image = QImage(64, 48, QImage.Format_RGB32)
    image.fill(Qt.white)
    assert image.save(buf, "JPEG")
    data = bytes(buf.data())
    header = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
    stop = threading.Event()
    seen = []
    def publish(frame):
        seen.append(frame.width())
        stop.set()
    stream(io.BytesIO(header + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n"), stop, publish)
    assert seen == [64]
    for invalid in [b"", header + b"4000001\r\n\r\n", header + b"3\r\n\r\nabc\r\n"]:
        with pytest.raises(ValueError):
            stream(io.BytesIO(invalid), threading.Event(), publish)
    assert seen == [64]


def test_views(app, monkeypatch):
    monkeypatch.setattr(Feed, "start", lambda self: None)
    tables = QWidget()
    w = Cameras(tables)
    w.show()
    f = w.feed
    f.last = time.monotonic()
    for key in IDS:
        f.status[key] = dict(online=True, actual_fps=12, device=key)
        f.frames[key] = (f.last, QImage(4, 3, QImage.Format_RGB32))
    w.refresh()
    assert all(t.image for t in w.tiles.values())
    assert w.tiles["hand_a"].title == "右手 A"
    assert w.tiles["hand_b"].title == "左手 B"
    assert w.small.indexOf(w.tiles["hand_b"]) < w.small.indexOf(w.tiles["hand_a"])
    f.offline_since["hand_a"] = f.last
    w.refresh()
    assert w.tiles["hand_a"].image is None and w.tiles["hand_b"].image
    f.frames["hand_a"] = (time.monotonic(), QImage(4, 3, QImage.Format_RGB32))
    w.refresh()
    assert w.tiles["hand_a"].image
    w.choose("hand_b")
    w.expand.click()
    assert tables.isHidden() and w.snap.isEnabled()
    f.frames["hand_b"] = (f.last-3, f.frames["hand_b"][1])
    w.refresh()
    assert not w.snap.isEnabled() and w.tiles["head"].image
    w.pause.click()
    assert f.stop.is_set() and w.feed is None and not any(t.image for t in w.tiles.values())
    w.pause.click()
    assert w.feed is not None
    w.hide()
    assert w.feed is None and not tables.isHidden()
    tables.close()


def test_site_scope(tmp_path, monkeypatch):
    envs = {}
    monkeypatch.setenv("PYTHONNOUSERSITE", "1")
    def record(args, **kw):
        envs[args[-1]] = kw["env"].get("PYTHONNOUSERSITE")
    monkeypatch.setattr("console.vendor_stack.subprocess.Popen", record)
    stack = Stack(tmp_path, lambda: None, lambda _: None)
    for name in ("hardware", "move", "mcp"):
        stack.launch(name, name)
    assert envs == {"hardware":"1", "move":"1", "mcp":None}
