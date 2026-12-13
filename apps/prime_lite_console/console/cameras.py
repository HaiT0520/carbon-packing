"""Read-only client for the shared loopback USB monitor. No ROS imports."""
from datetime import datetime
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import subprocess
import threading
import time

import yaml
from PyQt5.QtCore import Qt, QTimer, QStandardPaths, QRect, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QImage
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QSizePolicy

from .model import ROOT

LABELS = {"head": "头部", "hand_b": "左手 B", "hand_a": "右手 A"}
IDS = tuple(LABELS)
PORT = 8770


def stream(response, stop, publish):
    """Read the camera_monitor.py multipart format, bounding each frame."""
    while not stop.is_set():
        if response.readline(64).strip() != b"--frame":
            raise ValueError("missing boundary")
        if response.readline(128).strip() != b"Content-Type: image/jpeg":
            raise ValueError("unexpected frame type")
        key, _, size = response.readline(128).partition(b":")
        n = int(size)
        if key != b"Content-Length" or not 0 < n <= 4_000_000 or response.readline(4) != b"\r\n":
            raise ValueError("invalid size")
        image = QImage.fromData(response.read(n), "JPEG")
        if image.isNull() or response.read(2) != b"\r\n":
            raise ValueError("invalid jpeg")
        publish(image)


class Feed:
    """A single latest frame per device. Slow paints never queue old video."""
    def __init__(self):
        self.stop = threading.Event()
        self.frames = {}
        self.status = {}
        self.last = 0
        self.offline_since = {}

    def start(self):
        for key in ("status", *IDS):
            threading.Thread(target=self.read, args=(key,), daemon=True).start()

    def read(self, key):
        status = key == "status"
        tried = False
        def publish(image):
            self.frames[key] = (time.monotonic(), image)
        while not self.stop.is_set():
            conn = HTTPConnection("127.0.0.1", PORT, timeout=2)
            try:
                conn.request("GET", "/api/status" if status else "/stream/" + key)
                with conn.getresponse() as response:
                    if response.status != 200:
                        raise ValueError("monitor unavailable")
                    if not status:
                        stream(response, self.stop, publish)
                        return
                    data = json.loads(response.read(65536))
                    if data["service"] != "prime-lite-camera-monitor":
                        raise ValueError("unknown service")
                    self.status = {c["id"]: c for c in data["cameras"]}
                    self.last = time.monotonic()
                    for k, camera in self.status.items():
                        if not camera.get("online"):
                            self.offline_since[k] = self.last
            except (OSError, HTTPException, ValueError, TypeError, KeyError):
                if status:
                    self.status = {}
                    if not tried and not self.stop.is_set():
                        tried = True
                        start_service()
                else:
                    self.frames.pop(key, None)
            finally:
                conn.close()
            self.stop.wait(.75)


def start_service():
    try:
        project = yaml.safe_load((ROOT / "site.yaml").read_text(encoding="utf8"))["gripper_project"]
        service = Path(project).expanduser() / "scripts/camera_monitor.py"
        if service.is_file():
            subprocess.run(["/usr/bin/python3", str(service), "start", "--port", str(PORT)],
                           timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired, KeyError, TypeError, yaml.YAMLError):
        pass  # status polling continues, including if the service is started separately


class Tile(QWidget):
    selected = pyqtSignal(str)

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.image = None
        self.title = self.detail = ""
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点击切换主画面")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.selected.emit(self.key)

    def display(self, title, detail, image):
        if image is self.image and title == self.title and detail == self.detail:
            return
        self.title, self.detail, self.image = title, detail, image
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#10263d"))
        area = self.rect().adjusted(0, 0, 0, -26)
        if self.image is not None:
            dst = QRect(self.image.rect())
            dst.setSize(dst.size().scaled(area.size(), Qt.KeepAspectRatio))
            dst.moveCenter(area.center())
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(dst, self.image)
        else:
            p.setPen(QColor("#f6cf93"))
            p.drawText(area.adjusted(6, 0, -6, 0), Qt.AlignCenter | Qt.TextWordWrap, self.detail)
        bar = QRect(0, self.height()-26, self.width(), 26)
        p.fillRect(bar, QColor("#173751"))
        p.setPen(QColor("white"))
        p.drawText(bar.adjusted(9, 0, 0, 0), Qt.AlignVCenter, self.title)
        if self.image is not None:
            p.setPen(QColor("#ffd38a" if "暗" in self.detail else "#75edda"))
            p.drawText(bar.adjusted(0, 0, -9, 0), Qt.AlignRight | Qt.AlignVCenter, self.detail)


class Cameras(QWidget):
    expanded = pyqtSignal(bool)

    def __init__(self, tables):
        super().__init__()
        self.tables = tables
        self.feed = None
        self.tiles = {key: Tile(key) for key in IDS}
        self.primary = "head"
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 8, 8, 8)
        bar = QHBoxLayout()
        box.addLayout(bar)
        self.sides = QLabel("A 右手 · B 左手")
        self.sides.setObjectName("hint")
        self.snap = QPushButton("截主图")
        self.snap.setEnabled(False)
        self.snap.clicked.connect(self.save)
        self.pause = QPushButton("暂停")
        self.pause.setCheckable(True)
        self.pause.toggled.connect(self.toggle)
        self.expand = QPushButton("放大")
        self.expand.setCheckable(True)
        self.expand.toggled.connect(self.wide)
        for w in (self.sides, self.snap, self.pause, self.expand):
            bar.addWidget(w)
        self.views = QHBoxLayout()
        self.main = QVBoxLayout()
        self.small = QHBoxLayout()
        self.views.addLayout(self.main, 2)
        self.views.addLayout(self.small, 1)
        box.addLayout(self.views, 1)
        for tile in self.tiles.values():
            tile.selected.connect(self.choose)
            self.small.addWidget(tile, 1)
        self.choose(self.primary)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        box.addWidget(self.hint)
        self.saved_until = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.wide(False)

    def choose(self, key):
        self.primary = key
        for k, tile in self.tiles.items():
            self.main.removeWidget(tile)
            self.small.removeWidget(tile)
            (self.main if k == key else self.small).addWidget(tile, 1)
        self.snap.setEnabled(self.tiles[key].image is not None)

    def wide(self, value):
        self.tables.setHidden(value)
        self.expanded.emit(value)
        self.expand.setText("还原" if value else "放大")
        self.views.setDirection(self.views.LeftToRight if value else self.views.TopToBottom)
        self.small.setDirection(self.small.TopToBottom if value else self.small.LeftToRight)

    def showEvent(self, event):
        self.wide(self.expand.isChecked())
        self.toggle(self.pause.isChecked())

    def hideEvent(self, event):
        self.tables.show()
        self.expanded.emit(False)
        self.disconnect_feed()

    def disconnect_feed(self):
        self.timer.stop()
        if self.feed:
            self.feed.stop.set()
            self.feed = None
        self.refresh()

    def toggle(self, paused):
        self.pause.setText("继续" if paused else "暂停")
        if paused:
            self.disconnect_feed()
        elif self.feed is None and self.isVisible():
            self.feed = Feed()
            self.feed.start()
            self.timer.start(40)
            self.refresh()

    def refresh(self):
        now = time.monotonic()
        feed = self.feed
        status = feed.status if feed and now - feed.last < 2 else {}
        count = 0
        for key, title in LABELS.items():
            info = status.get(key, {})
            stamp, image = feed.frames.get(key, (0, None)) if feed else (0, None)
            if (not info.get("online") or now - stamp >= 2 or image is None
                    or stamp <= feed.offline_since.get(key, 0)):
                image = None
                detail = (info.get("error") or "等待实时画面") if feed else "已暂停显示"
            else:
                detail = ("偏暗 · " if info.get("dark") else "") + str(info.get("actual_fps", "—")) + " fps"
                count += 1
            self.tiles[key].display(title, detail, image)
            if info:
                self.tiles[key].setToolTip(f"{title} · 自动恢复 {info.get('recoveries', 0)} 次 · 点击切换主视角")
        self.snap.setEnabled(self.tiles[self.primary].image is not None)
        if not feed or now >= self.saved_until:
            self.hint.setText((f"{count} / 3 在线    ·    点击画面切换主视角" if status else
                               "正在连接本机监控  ·  127.0.0.1:8770") if feed else "仅暂停显示，采集与控制继续")

    def save(self):
        self.refresh()
        image = self.tiles[self.primary].image
        if image is None:
            return
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)) / "PrimeLite"
        path = folder / f"{self.primary}-{datetime.now():%Y%m%d-%H%M%S-%f}.jpg"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            ok = image.save(str(path), "JPEG", 95)
        except OSError:
            ok = False
        self.saved_until = time.monotonic() + 3
        self.hint.setText("已保存到 " + str(folder) if ok else "截图保存失败")
