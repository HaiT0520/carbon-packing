from PyQt5.QtCore import Qt, QPointF, QRectF, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QLinearGradient
from PyQt5.QtWidgets import QWidget
from .model import NAMES, MOTORS, GRIP, LINK, fk, show


def pen(c, w=1, dash=False):
    return QPen(QColor(c), w, Qt.DashLine if dash else Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


class Arms(QWidget):
    picked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 180)
        self.q = self.draft = {}
        self.axis = NAMES[0]
        self.hits = []
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        if self.hits:
            d, n = min(((pt - e.pos()).manhattanLength(), n) for pt, n in self.hits)
            if d < 22:
                self.picked.emit(n)

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(p.Antialiasing)
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0, QColor("#162d46"))
        bg.setColorAt(1, QColor("#0d2035"))
        p.setBrush(bg)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(self.rect()), 10, 10)
        self.hits = []
        xyz = fk(self.q)
        draft = fk(self.draft) if self.draft else {}
        for i, label in enumerate(("正视  /  XZ", "侧视  /  YZ")):
            box = QRectF(i * w / 2 + 4, 30, w / 2 - 8, h - 58)
            center = box.center()

            def pt(v):
                return QPointF(center.x() + v[i] * scale, center.y() - (v[2] - 0.595) * scale)

            ext = [v for d in (xyz, draft) for k, v in d.items() if k != "world_root"]
            scale = min(
                (box.width() - 14) / max(0.55, 2 * max(abs(v[i]) for v in ext)),
                (box.height() - 12) / max(0.86, 2 * max(abs(v[2] - 0.595) for v in ext)),
            )
            p.setPen(pen("#28425a", 0.8))
            for j in range(-9, 10):
                x = center.x() + j * scale * 0.1
                y = center.y() + j * scale * 0.1
                if box.left() < x < box.right():
                    p.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom()))
                if box.top() < y < box.bottom():
                    p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            p.setPen(QColor("#b6ccdf"))
            p.drawText(int(box.x() + 10), 21, label)
            if not i:
                p.drawText(int(box.right() - 64), 21, "左臂  +X")
            p.setPen(pen("#456079", 5))
            p.drawLine(pt([0, 0, 0.23]), pt(xyz["head_camera_link"]))
            p.setPen(pen("#7893aa", 3))
            p.drawLine(pt([-0.08, 0, 0.23]), pt([0.08, 0, 0.23]))
            p.setBrush(QColor("#0d2035"))
            p.drawRoundedRect(
                QRectF(
                    pt(xyz["head_camera_link"]) - QPointF(10, 5),
                    pt(xyz["head_camera_link"]) + QPointF(10, 5),
                ),
                3,
                3,
            )
            for isdraft, points in ((False, xyz), (True, draft)):
                for side, base in ((0, "#3dddd1"), (8, "#7aabff")):
                    prev = pt([0, 0, 0.79])
                    for n in NAMES[side : side + 8]:
                        if LINK[n] not in points:
                            break
                        cur = pt(points[LINK[n]])
                        color = "#ffbc68" if isdraft else base
                        if not isdraft:
                            p.setPen(pen("#081929", 9))
                            p.drawLine(prev, cur)
                        p.setPen(pen(color, 1.5 if isdraft else 5, isdraft))
                        p.drawLine(prev, cur)
                        if n in GRIP:
                            other = pt(points[LINK[n + "_passive_joint"]])
                            p.drawLine(prev, other)
                            for a in (cur, other):
                                delta = a - prev
                                p.drawLine(a, a + delta * 0.26)
                        if not isdraft and n in self.q:
                            self.hits.append((cur, n))
                            p.setBrush(QColor("#10253b"))
                            p.setPen(pen(base, 2))
                            p.drawEllipse(cur, 4, 4)
                        prev = cur
            if LINK[self.axis] in xyz and self.axis in self.q:
                a = pt(xyz[LINK[self.axis]])
                p.setBrush(QColor("#ffd07a"))
                p.setPen(pen("#ffffff", 1.5))
                p.drawEllipse(a, 5, 5)
                p.setBrush(Qt.NoBrush)
                p.setPen(pen("#ffcb72", 1.5))
                p.drawEllipse(a, 10, 10)
                p.drawText(int(a.x()) + 6, int(a.y()) - 9, str(MOTORS[self.axis]["id"]))
        p.setPen(pen("#324960"))
        p.drawLine(w // 2, 10, w // 2, h - 30)
        for j, (c, label) in enumerate([("#3dddd1", "左臂"), ("#7aabff", "右臂"), ("#ffbc68", "草稿")]):
            x = w // 2 - 126 + 88 * j
            p.setPen(pen(c, 2, j == 2))
            p.drawLine(x, h - 14, x + 23, h - 14)
            p.setPen(QColor("#d9e7f5"))
            p.drawText(x + 30, h - 10, label)


class Chart(QWidget):
    def __init__(self):
        super().__init__()
        self.samples = []
        self.axis = NAMES[0]
        self.setMinimumHeight(88)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(p.Antialiasing)
        r = QRectF(58, 10, self.width() - 70, self.height() - 33)
        values = [show(self.axis, v) for _, a, b in self.samples for v in (a, b) if v is not None]
        if not values:
            p.setPen(QColor("#748699"))
            p.drawText(self.rect(), Qt.AlignCenter, "—  暂无该轴实测")
            return
        low, high = min(values), max(values)
        pad = max((high - low) * 0.12, 0.02)
        low -= pad
        high += pad
        end = self.samples[-1][0]
        for k in range(3):
            y = r.top() + r.height() * k / 2
            p.setPen(pen("#dfebef"))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor("#63798d"))
            p.drawText(1, int(y) + 4, f"{high - (high - low) * k / 2:.2f}")
            p.drawText(
                int(r.left() + r.width() * k / 2) - 12, self.height() - 4, ["−8 s", "−4 s", "当前"][k]
            )
        p.setClipRect(r.adjusted(-1, -2, 1, 2))
        for i, c in [(2, "#f39428"), (1, "#048a88")]:
            p.setPen(pen(c, 2, i == 2))
            prev = None
            for row in self.samples:
                if row[i] is None:
                    prev = None
                    continue
                cur = QPointF(
                    r.right() + (row[0] - end) * r.width() / 8,
                    r.bottom() - (show(self.axis, row[i]) - low) * r.height() / (high - low),
                )
                if prev is not None:
                    p.drawLine(prev, cur)
                prev = cur
            if prev is not None:
                p.drawPoint(prev)
