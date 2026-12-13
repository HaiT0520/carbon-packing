import json
import os
import queue
import sys
import time
from collections import deque
from pathlib import Path
from PyQt5.QtCore import Qt, QProcess, QProcessEnvironment, QTimer, QEvent
from PyQt5.QtGui import QColor, QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QFrame,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QComboBox,
    QDoubleSpinBox,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QAbstractItemView,
    QHeaderView,
    QLineEdit,
    QTextBrowser,
    QFileDialog,
    QShortcut,
    QSizePolicy,
    QCheckBox, QMessageBox, QDialog, QDialogButtonBox,
)
from .model import ROOT, NAMES, MOTORS, GRIP, ARMS, LIMITS, MODES, si, show, unit
from .records import Recorder, DATA
from .motion import Plan
from .views import Arms, Chart
from .diagnostics import explain, latest_failure
from .cameras import Cameras


def label(text="", name=""):
    b = QLabel(text)
    b.setObjectName(name)
    b.setTextFormat(Qt.PlainText)
    b.setMinimumWidth(0)
    b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return b


def button(text, fn=None, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    if fn:
        b.clicked.connect(lambda: fn())
    return b


def combo(values):
    b = QComboBox()
    b.addItems(values)
    b.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    b.setMinimumContentsLength(3)
    return b


def spin(lo, hi, v, suffix=" s", places=2):
    b = QDoubleSpinBox()
    b.setDecimals(places)
    b.setRange(lo, hi)
    b.setValue(v)
    b.setSingleStep(0.1)
    b.setSuffix(suffix)
    b.setKeyboardTracking(False)
    return b


def layout(parent, margin=10, gap=7):
    l = QVBoxLayout(parent)
    l.setContentsMargins(margin, margin, margin, margin)
    l.setSpacing(gap)
    return l


def row(l, *widgets):
    h = QHBoxLayout()
    h.setSpacing(6)
    for w in widgets:
        if isinstance(w, str):
            w = QLabel(w)
        h.addWidget(
            w,
            1 if isinstance(w, QLabel) and w.sizePolicy().horizontalPolicy() == QSizePolicy.Ignored else 0,
        )
    l.addLayout(h)
    return h


def card(l, stretch=0):
    w = QFrame()
    w.setObjectName("card")
    l.addWidget(w, stretch)
    return layout(w)


def table(headers, rows):
    t = QTableWidget(rows, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.horizontalHeader().setMinimumSectionSize(26)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.verticalHeader().setMinimumSectionSize(20)
    t.verticalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return t


def item(t, i, j, value, color="#253f55"):
    a = t.item(i, j)
    if a is None:
        a = QTableWidgetItem()
        a.setTextAlignment(Qt.AlignCenter)
        t.setItem(i, j, a)
    if a.text() != str(value):
        a.setText(str(value))
    if a.foreground().color().name() != color:
        a.setForeground(QColor(color))
    return a


def fmt(n, v):
    return "—" if v is None else f"{show(n, v):.2f}"


class Window(QMainWindow):
    def __init__(self, initial="sim"):
        super().__init__()
        self.setWindowTitle("Prime Lite  ·  16 轴调试台  ·  三路监控")
        self.setWindowIcon(QIcon(str(ROOT / "prime.svg")))
        self.resize(1340, 710)
        self.setMinimumSize(1180, 660)
        self.setStyleSheet((ROOT / "console/style.qss").read_text(encoding="utf8"))
        self.axis = NAMES[0]
        self.mode = "sim"
        self.s = {}
        self.draft = {}
        self.book = dict(format="prime-si-v1", poses={}, steps=[])
        self.rec = Recorder()
        self.samples = deque(maxlen=480)
        self.proc = None
        self.nextmode = None
        self.quitting = False
        self.jogging = False
        self.expected = False
        self.last_time = 0
        self.path = ROOT / "fixtures/manual16.csv"
        self.posefile = DATA / "poses.json"
        self.root = QWidget()
        self.root.setObjectName("main")
        self.setCentralWidget(self.root)
        page = layout(self.root, 0, 0)
        top = QFrame()
        top.setObjectName("top")
        tl = layout(top, 10)
        page.addWidget(top)
        self.modes = combo(MODES.values())
        self.modes.setMinimumWidth(128)
        self.owner = label("启动中", "tag")
        self.state = label()
        self.fresh = label()
        self.stop = button("■   软件停止   Esc", self.halt, "stop")
        self.stop.setToolTip("仅停止本调试台的会话。只读模式不控制硬件。")
        brand = label("◈  PRIME  LITE", "brand")
        brand.setFixedWidth(173)
        row(
            tl,
            brand,
            self.modes,
            self.owner,
            self.state,
            self.fresh,
            button("导出日志", self.export),
            self.stop,
        )
        body = QHBoxLayout()
        body.setContentsMargins(10, 10, 10, 6)
        body.setSpacing(10)
        page.addLayout(body, 1)
        telemetry = QWidget()
        left = layout(telemetry, 0)
        body.addWidget(telemetry, 36)
        self.middle = QTabWidget()
        posture = QWidget()
        center = layout(posture, 5)
        self.cameras = Cameras(telemetry)
        self.middle.addTab(self.cameras, "三路监控")
        self.middle.addTab(posture, "姿态与曲线")
        self.middle.setCurrentIndex(0 if initial == "grip" else 1)
        body.addWidget(self.middle, 35)
        self.tables = []
        self.bus = []
        for j, side in enumerate(["左臂", "右臂"]):
            l = card(left, 1)
            bus = label("等待", "hint")
            self.bus.append(bus)
            bus.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row(l, label(side + "   /   0" + str(j + 1), "title"), bus)
            t = table(["ID", "关节", "实测", "草稿", "误差", "状态"], 8)
            t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
            t.setColumnWidth(0, 32)
            t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
            t.setColumnWidth(1, 94)
            t.setMinimumHeight(193)
            for i, n in enumerate(NAMES[j * 8 : j * 8 + 8]):
                item(t, i, 0, MOTORS[n]["id"], "#5c7488")
                item(t, i, 1, MOTORS[n]["zh"]).setToolTip(n)
            t.cellClicked.connect(lambda i, k, j=j: self.select(NAMES[j * 8 + i], from_table=True))
            t.currentCellChanged.connect(
                lambda i, k, x, y, j=j: self.select(NAMES[j * 8 + i], from_table=True) if i >= 0 else None
            )
            self.tables.append(t)
            l.addWidget(t)
        left.addWidget(label("关节 °   /   夹爪净开口 mm   ·   误差 = 指令 − 实测", "hint"))
        self.view = Arms()
        self.view.picked.connect(self.select)
        center.addWidget(self.view, 56)
        l = card(center, 44)
        self.head = label("", "title")
        self.val = label("", "info")
        self.val.setAlignment(Qt.AlignCenter)
        row(l, self.head, self.val)
        self.detail = label("", "hint")
        self.detail.setWordWrap(True)
        l.addWidget(self.detail)
        self.passive = label("", "hint")
        l.addWidget(self.passive)
        self.chart = Chart()
        l.addWidget(self.chart, 1)
        row(l, label("近 8 秒", "hint"), QLabel("实测 ━  "), QLabel("指令 ┄ "))
        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(345)
        body.addWidget(self.tabs, 29)
        self.cameras.expanded.connect(lambda wide: body.setStretch(1, 71 if wide else 35))
        self.make_controls()
        self.make_book()
        self.make_play()
        self.make_status()
        self.make_grip()
        self.make_single()
        bottom = QHBoxLayout()
        bottom.setContentsMargins(10, 0, 10, 7)
        self.notice = label("等待本机执行端", "info")
        bottom.addWidget(self.notice, 1)
        bottom.addWidget(QLabel("软件停止不能替代硬件急停"))
        page.addLayout(bottom)
        self.modes.activated.connect(lambda i: self.switch(list(MODES)[i]))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pulse)
        self.timer.start(100)
        QShortcut(QKeySequence("Esc"), self, activated=self.halt, context=Qt.ApplicationShortcut)
        QApplication.instance().installEventFilter(self)
        self.select(self.axis)
        self.launch(initial)
        if self.posefile.exists():
            self.rec.send("load", self.posefile)

    def tab(self, title):
        w = QWidget()
        self.tabs.addTab(w, title)
        return layout(w, 11, 8)

    def make_controls(self):
        l = self.tab("调节")
        self.syncbtn = button("同步实测", self.sync)
        self.editname = label("", "title")
        row(l, self.editname, self.syncbtn)
        self.range = label("", "hint")
        l.addWidget(self.range)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 10000)
        self.slider.valueChanged.connect(self.slide)
        l.addWidget(self.slider)
        self.value = spin(-360, 360, 0, "", 3)
        self.value.setMinimumWidth(105)
        self.value.valueChanged.connect(self.edit)
        self.minus = button("− 0.5", lambda: self.nudge(-0.5))
        self.plus = button("+ 0.5", lambda: self.nudge(0.5))
        row(l, self.minus, self.value, self.plus)
        self.jogs = []
        for sign in [-1, 1]:
            b = button(("−" if sign < 0 else "+") + "  按住点动")
            b.pressed.connect(lambda sign=sign: self.jog(sign))
            b.released.connect(self.release)
            self.jogs.append(b)
        row(l, *self.jogs)
        self.scope = combo(["单关节", "当前臂", "双臂"])
        self.scope.currentIndexChanged.connect(self.invalidate)
        self.duration = spin(0.05, 600, 2.0)
        self.duration.valueChanged.connect(self.invalidate)
        row(l, "范围", self.scope, "时长", self.duration)
        self.scopeinfo = label("", "hint")
        self.scopeinfo.setWordWrap(True)
        l.addWidget(self.scopeinfo)
        self.preview = button("预览草稿", self.preview_draft)
        self.back = button("预览回位", lambda: self.request(back=True))
        row(l, self.preview, self.back)
        self.summary = label("等待预览 · 拖动仅改草稿", "info")
        self.summary.setWordWrap(True)
        l.addWidget(self.summary)
        self.review = table(["帧 / ID", "起点", "终点", "变化量"], 0)
        self.review.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.review.verticalHeader().setDefaultSectionSize(24)
        self.review.setMinimumHeight(58)
        l.addWidget(self.review, 1)
        self.execute = button("执行已检查的路径", self.run_plan, "action")
        l.addWidget(self.execute)
        self.editors = [
            self.syncbtn,
            self.slider,
            self.value,
            self.minus,
            self.plus,
            self.scope,
            self.duration,
            self.preview,
        ]
        self.execute.setEnabled(False)

    def make_book(self):
        l = self.tab("姿态序列")
        self.name = QLineEdit()
        self.name.setPlaceholderText("新姿态名称")
        self.name.setMaxLength(48)
        row(
            l,
            self.name,
            button("记录实测", lambda: self.store(True)),
            button("存草稿", lambda: self.store(False)),
        )
        self.poses = combo([])
        row(l, self.poses, button("载入", self.load_pose), button("删除", self.delete_pose))
        row(l, button("导入 JSON", self.import_book), button("导出 JSON", self.export_book))
        l.addWidget(label("动作序列", "title"))
        self.steps = table(["姿态", "运动 / s", "停留 / s"], 0)
        self.steps.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.steps.verticalHeader().setDefaultSectionSize(34)
        self.steps.setMinimumHeight(90)
        l.addWidget(self.steps, 1)
        row(
            l,
            button("+ 添加帧", self.add_step),
            button("↑", lambda: self.move(-1)),
            button("↓", lambda: self.move(1)),
            button("移除", lambda: self.move(0)),
        )
        self.stepinfo = label("", "hint")
        self.stepinfo.setWordWrap(True)
        l.addWidget(self.stepinfo)
        row(
            l,
            button("单步预览", lambda: self.sequence(True)),
            button("预演全序列", lambda: self.sequence(False), "action"),
        )
        l.addWidget(label("预演后请在调节页核对路径并执行。", "hint"))

    def make_play(self):
        l = self.tab("回放")
        l.addWidget(label("独立记录   /   仅查看", "title"))
        self.files = combo(
            ["manual16.csv", "trace16.csv", "trace14.csv", "dropout14.csv", "gap18.csv", "gap28.csv"]
        )
        row(
            l,
            self.files,
            button("载入样本", lambda: self.open_play(ROOT / "fixtures" / self.files.currentText())),
        )
        l.addWidget(button("打开本地 CSV…", self.open_play))
        self.playname = label("", "info")
        l.addWidget(self.playname)
        self.scrub = QSlider(Qt.Horizontal)
        self.scrub.setRange(0, 100000)
        self.scrub.sliderMoved.connect(self.seek)
        self.scrub.sliderReleased.connect(lambda: self.seek(self.scrub.value()))
        self.timeview = label()
        l.addWidget(self.timeview)
        l.addWidget(self.scrub)
        self.toggle = button("播放", lambda: self.send("toggle"), "action")
        self.speed = combo(["0.25×", "0.5×", "1×", "2×", "4×", "8×"])
        self.speed.setCurrentIndex(2)
        self.speed.activated.connect(lambda: self.send("speed", speed=float(self.speed.currentText()[:-1])))
        self.alert = button("下一故障", lambda: self.send("alert"))
        row(l, self.toggle, self.speed, self.alert)
        self.playinfo = label("", "warning")
        self.playinfo.setWordWrap(True)
        l.addWidget(self.playinfo)
        self.playdiag = QTextBrowser()
        l.addWidget(self.playdiag, 1)

    def make_status(self):
        l = self.tab("诊断")
        self.status = QTextBrowser()
        l.addWidget(self.status, 1)
        l.addWidget(button("查看最近一次故障", self.last_failure))
        l.addWidget(button("打开日志目录", self.folder))

    def make_single(self):
        l = self.tab("单轴")
        self.single_name = combo([f'{MOTORS[n]["id"]}   {MOTORS[n]["zh"]}' for n in NAMES])
        self.single_name.setMinimumWidth(160)
        row(l, label("真机单轴", "title"), self.single_name)
        self.single_name.activated.connect(lambda i: self.select(NAMES[i]))
        self.single_read = label("", "info")
        self.single_bounds = label("", "hint")
        l.addWidget(self.single_read)
        l.addWidget(self.single_bounds)
        self.single_value = spin(-360, 360, 0, " °", 2)
        self.single_value.setMinimumWidth(120)
        self.single_sync = button("同步实测", self.reset_single)
        row(l, label("目标", "title"), self.single_value, self.single_sync)
        self.single_step = combo(["0.1", "0.5", "1", "2", "5"])
        self.single_step.setCurrentIndex(1)
        self.single_value.setSingleStep(.5)
        self.single_step.setMinimumWidth(70)
        self.single_step.currentTextChanged.connect(lambda v: self.single_value.setSingleStep(float(v)))
        self.single_minus = button("－ 减少", lambda: self.bump_single(-1))
        self.single_plus = button("＋ 增加", lambda: self.bump_single(1))
        row(l, "步长", self.single_step, self.single_minus, self.single_plus)
        self.single_summary = label("", "hint")
        self.single_summary.setWordWrap(True)
        l.addWidget(self.single_summary)
        self.single_ack = QCheckBox("已核对轴号、方向、空载、净空、支撑和急停")
        l.addWidget(self.single_ack)
        self.single_go = button("执行单轴", self.send_single, "action")
        l.addWidget(self.single_go)
        self.single_info = QTextBrowser()
        self.single_info.setMinimumHeight(64)
        l.addWidget(self.single_info, 1)
        self.single_end = button("整机收工 · 失能", lambda: self.grip_send("shutdown"))
        row(l, button("返回双爪与使能", lambda: self.tabs.setCurrentIndex(4)), self.single_end)
        self.single_axis = self.single_generation = None
        self.single_pending = False
        self.single_value.valueChanged.connect(self.single_edited)
        self.single_direction = 0
        self.single_ack.toggled.connect(self.confirm_single)
        self.tabs.currentChanged.connect(self.clear_confirmation)

    def clear_confirmation(self, index):
        self.single_ack.setChecked(False)
        self.grip_confirm.setChecked(False)
        if index == 5 and self.mode == "grip" and not self.s.get("busy") and self.grip_sent is None:
            self.reset_single()

    def reset_single(self):
        n = self.axis
        v = self.s.get("q", {}).get(n)
        self.single_axis = n
        self.single_has_data = v is not None
        self.single_generation = self.s.get("generation")
        self.single_name.setCurrentIndex(NAMES.index(n))
        self.single_value.blockSignals(True)
        self.single_value.setSuffix(" " + unit(n))
        self.single_value.setRange(*((0, 94) if n in GRIP else (-360, 360)))
        self.single_value.setValue(show(n, v) if v is not None else 0)
        self.single_value.blockSignals(False)
        self.single_dirty = False
        self.single_ack.setChecked(False)
        self.render_single(self.s)

    def single_edited(self):
        self.single_dirty = True
        self.single_ack.setChecked(False)
        self.render_single(self.s)

    def confirm_single(self, checked):
        self.single_direction = 0
        if checked:
            v = self.s.get("q", {}).get(self.axis)
            if v is not None:
                self.single_direction = 1 if self.single_value.value() > show(self.axis, v) else -1
        self.render_single(self.s)

    def bump_single(self, sign):
        if not self.single_dirty:
            self.reset_single()
        self.single_value.setValue(self.single_value.value() + sign*float(self.single_step.currentText()))

    def render_single(self, s):
        if self.mode != "grip":
            return
        n = self.axis
        v = s.get("q", {}).get(n)
        busy = bool(s.get("busy") or self.grip_sent is not None)
        ready = bool(s.get("active") and s.get("ready") and not busy and v is not None
                     and not s.get("reason") and time.monotonic()-self.last_time < 2)
        if (self.single_axis != n or (ready and not self.single_has_data)
                or (not busy and self.single_generation != s.get("generation"))):
            self.reset_single()
            return
        if not busy:
            self.single_pending = False
        self.single_name.setEnabled(not busy)
        for table_widget in self.tables:
            table_widget.setEnabled(not busy)
        for w in (self.single_value, self.single_step, self.single_minus, self.single_plus, self.single_sync):
            w.setEnabled(ready)
        self.single_end.setEnabled(bool(s.get("active") and not busy))
        lo, hi = [show(n, a) for a in LIMITS[n]]
        self.single_bounds.setText(f"范围 {lo:.2f} ～ {hi:.2f} {unit(n)}   ·   ＋ / － 只编辑目标")
        name = f'{MOTORS[n]["zh"]}  ID {MOTORS[n]["id"]}'
        effort = s.get("diag", {}).get(n, {}).get("effort")
        torque = f"   {effort:.2f} Nm" if n in ARMS and effort is not None else ""
        self.single_read.setText(f"{name}   实测 {fmt(n, v)} {unit(n)}{torque}")
        value = self.single_value.value()
        allowed = ready and self.single_dirty and lo <= value <= hi and abs(value-show(n, v)) >= .005
        if not allowed or self.single_direction * (value-show(n, v)) < 0:
            self.single_ack.setChecked(False)
        self.single_ack.setEnabled(bool(allowed))
        self.single_go.setEnabled(bool(allowed and self.single_ack.isChecked()))
        self.single_go.setText(f"执行 {name} → {value:.2f} {unit(n)}")
        delta = f"{value-show(n, v):+.2f} {unit(n)}" if v is not None else "—"
        rate = "净开口 25 mm/s" if n in GRIP else "最高约 5.73°/s"
        self.single_summary.setText(f"变化 {delta}   ·   {rate}\n仅选中轴设目标，其余轴保持。执行前检查路径自碰撞。")
        message = s.get("note", "")
        if s.get("reason"):
            message = explain(s.get("diagnostic")) or s["reason"]
            message += "\n" + s.get("note", "")
        elif not s.get("active") and not busy and not s.get("spent"):
            message = "请先在「双爪」页启动并使能 16 轴。"
        elif ready and not lo <= value <= hi:
            message = "目标超出关节范围，请重新输入。"
        elif ready and self.single_dirty:
            message = "确认现场无障碍物和人员。模型不包含工位、线缆和周围物体。Esc 停止动作，电机仍使能。"
        if s.get("can_start") and s.get("spent"):
            message = "点「返回双爪与使能」可重新连接。\n" + message
        if self.single_info.toPlainText() != message:
            self.single_info.setPlainText(message)

    def send_single(self):
        if self.mode != "grip" or self.tabs.currentIndex() != 5:
            return
        self.render_single(self.s)
        if not self.single_go.isEnabled() or self.single_axis != self.axis:
            return
        self.grip_sent = self.s["generation"]
        self.single_pending = True
        self.send("single", generation=self.grip_sent, confirmed=True, axis=self.axis,
                  value=self.single_value.value(), issued=time.monotonic())
        self.single_ack.setChecked(False)
        self.render_grip(self.s)
        self.render_single(self.s)

    def make_grip(self):
        l = self.tab("双爪")
        self.grip_sent = None
        self.grip_enter = button("进入原厂 16 轴模式", lambda: self.switch("grip"), "action")
        l.addWidget(self.grip_enter)
        l.addWidget(label("原厂 16 轴  /  空载开合", "title"))
        self.grip_notice = label("", "warning")
        self.grip_notice.setWordWrap(True)
        l.addWidget(self.grip_notice)
        self.grip_start = button("启动并使能 16 轴", lambda: self.grip_send("start16"))
        self.grip_end = button("整机收工 · 失能", lambda: self.grip_send("shutdown"))
        row(l, self.grip_start, self.grip_end)
        self.grip_readout = label("", "info")
        l.addWidget(self.grip_readout)
        self.grip_side = combo(["左爪 18", "右爪 28", "双爪 · 先左后右"])
        self.grip_side.setMinimumWidth(145)
        self.grip_side.currentIndexChanged.connect(self.grip_select)
        row(l, "调节对象", self.grip_side)
        self.gap = spin(0, 94, 5, " mm", 1)
        self.gap.setMinimumWidth(104)
        self.gap.setSingleStep(.5)
        default = button("默认 5", lambda: self.gap.setValue(5))
        full = button("全开 94", lambda: self.gap.setValue(94))
        row(l, "净开口", self.gap, default, full)
        self.grip_slider = QSlider(Qt.Horizontal)
        self.grip_slider.setRange(0, 940)
        self.grip_slider.setValue(50)
        self.grip_slider.valueChanged.connect(lambda x: self.gap.setValue(x / 10))
        self.gap.valueChanged.connect(lambda x: self.grip_slider.setValue(round(x * 10)))
        l.addWidget(self.grip_slider)
        l.addWidget(label("单指 12.5 mm/s   ·   净开口 25 mm/s   ·   滑块仅编辑", "hint"))
        self.grip_confirm = QCheckBox("已核对空载、线缆、净空、支撑和急停")
        self.grip_confirm.toggled.connect(lambda: self.render_grip(self.s))
        self.gap.valueChanged.connect(lambda: self.grip_confirm.setChecked(False))
        l.addWidget(self.grip_confirm)
        self.grip_go = button("执行目标", lambda: self.grip_send("grip"), "action")
        self.grip_cycle = button("往返 5 → 94 → 5", lambda: self.grip_send("grip", True))
        row(l, self.grip_go, self.grip_cycle)
        self.grip_log = QTextBrowser()
        self.grip_log.setMinimumHeight(56)
        l.addWidget(self.grip_log, 1)
        self.grip_fields = [self.grip_side, self.gap, self.grip_slider, default, full]

    def grip_select(self, i):
        self.grip_confirm.setChecked(False)
        if i < 2:
            self.select(GRIP[i])

    def grip_send(self, op, cycle=False):
        if self.mode != "grip" or self.grip_sent is not None or self.s.get("busy"):
            return
        if op == "shutdown":
            if QMessageBox.warning(self, "原厂整机收工", "将关闭原厂栈并失能全部 16 轴。双臂会下沉。已做好支撑？",
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        elif self.tabs.currentIndex() != 4 or not self.grip_confirm.isChecked():
            return
        if op == "start16":
            if not self.grip_start.isEnabled() or time.monotonic() - self.last_time >= 2:
                return
            self.gap.setValue(5)
            self.grip_side.setCurrentIndex(0)
            self.single_ack.setChecked(False)
            self.msg("正在启动原厂 16 轴")
        self.grip_sent = self.s.get("generation")
        self.send(op, generation=self.grip_sent, confirmed=True, cycle=cycle,
                  side=("left", "right", "both")[self.grip_side.currentIndex()], gap=self.gap.value())
        self.render_grip(self.s)

    def render_grip(self, s):
        live = self.mode == "grip"
        if self.grip_sent is not None and s.get("generation") != self.grip_sent:
            self.grip_sent = None
        busy = bool(s.get("busy") or self.grip_sent is not None)
        ready = bool(live and s.get("ready"))
        active = bool(live and s.get("active"))
        can = live and not busy and "generation" in s
        self.grip_enter.setVisible(not live)
        startable = (not active and not ready and not s.get("final")
                     and s.get("can_start", not s.get("spent")))
        retry = startable and s.get("spent")
        if not can or not (ready or startable):
            self.grip_confirm.setChecked(False)
        self.grip_confirm.setEnabled(can and (ready or startable))
        self.grip_confirm.setText("已排查并核对失能、支撑、净空和急停" if retry else
                                  "已核对空载、线缆、净空、支撑和急停")
        allowed = can and self.grip_confirm.isChecked()
        self.grip_start.setText("重连并使能 16 轴" if retry else "启动并使能 16 轴")
        self.grip_start.setEnabled(allowed and startable)
        self.grip_end.setEnabled(can and active)
        self.grip_go.setText(["执行左爪", "执行右爪", "依次执行双爪"][self.grip_side.currentIndex()])
        self.grip_go.setEnabled(allowed and ready)
        self.grip_cycle.setEnabled(allowed and ready)
        for w in self.grip_fields:
            w.setEnabled(live and not busy)
        self.grip_notice.setText(((s.get("diagnostic") or {}).get("title") or s.get("reason") or s.get("note") or "等待执行端") if live else
                                 "仅切换界面，不会自动接触设备。使能时双臂同时保持姿态。")
        text = []
        for side, axis, title in zip(("left", "right"), GRIP, ("左 18", "右 28")):
            q = s.get("q", {}).get(axis) if live else None
            text.append(f"{title}    {fmt(axis, q)} mm    {s.get('phases', {}).get(side, '—')}")
        self.grip_readout.setText("\n".join(text))
        history = []
        for r in s.get("results", []):
            mark = " · 空载端点验收" if r["endpoint_accepted"] else ""
            side = "左" if r["side"] == "left" else "右"
            history.append(f"{side} {r['target_mm']:g} → {r['measured_mm']:.2f} mm   {r['phase']}{mark}")
            if r['reason']:
                history.append(r['reason'])
        info = "\n".join(history) or "就绪后点左侧任一电机进入「单轴」。Esc 只请求停止动作，收工须支撑双臂并整机失能。"
        if live and s.get("diagnostic"):
            info = (explain(s["diagnostic"]) + "\n\n当前停机状态\n" + s["state"]
                    + "\n" + s.get("note", "") + ("\n\n动作记录\n" + info if history else ""))
        if live and retry:
            info = "已结束上次尝试。核对现场后重新勾选，点「重连并使能 16 轴」。\n\n" + info
        elif live and active and s.get("reason") and not busy:
            info = "请先支撑双臂并执行「整机收工 · 失能」。\n\n" + info
        if self.grip_log.toPlainText() != info:
            self.grip_log.setPlainText(info)
            self.grip_log.verticalScrollBar().setValue(0 if s.get("diagnostic") else self.grip_log.verticalScrollBar().maximum())

    def last_failure(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("最近一次故障 · 历史记录")
        dialog.resize(650, 540)
        box = QVBoxLayout(dialog)
        text = QTextBrowser()
        text.setPlainText(latest_failure(DATA))
        box.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        box.addWidget(buttons)
        dialog.exec_()

    def folder(self):
        from PyQt5.QtGui import QDesktopServices
        from PyQt5.QtCore import QUrl

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA / "logs")))

    def msg(self, text, bad=False):
        self.notice.setText(text)
        self.notice.setToolTip(text)
        self.notice.setObjectName("fault" if bad else "info")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)

    def send(self, op, **kw):
        if self.proc and self.proc.state() == QProcess.Running:
            self.proc.write((json.dumps(dict(op=op, **kw)) + "\n").encode())

    def switch(self, mode):
        if self.mode == "grip" and (self.s.get("active") or self.s.get("busy") or self.grip_sent is not None):
            self.modes.setCurrentIndex(list(MODES).index("grip"))
            self.msg("请先停止动作并完成整机收工", True)
            return
        if self.quitting or self.nextmode:
            return
        if mode == self.mode and mode != "play" and self.proc and self.proc.state():
            return
        if self.proc and self.proc.state():
            self.nextmode = mode
            self.modes.setEnabled(False)
            if self.proc.state() == QProcess.Starting:
                self.proc.started.connect(lambda: self.send("quit", why="切换模式"))
            self.modes.setCurrentIndex(list(MODES).index(self.mode))
            self.send("quit", why="切换模式")
        else:
            self.launch(mode)

    def launch(self, mode):
        self.mode = mode
        self.s = {}
        self.samples.clear()
        self.draft = {}
        self.expected = False
        self.execute.setEnabled(False)
        self.review.setRowCount(0)
        self.summary.setText("等待预览 · 拖动仅改草稿")
        self.ticket = None
        self.jogging = False
        self.modes.setCurrentIndex(list(MODES).index(mode))
        self.scope.setCurrentIndex(0)
        self.modes.setEnabled(True)
        self.speed.setCurrentIndex(2)
        self.grip_side.setCurrentIndex(0)
        self.gap.setValue(5)
        self.grip_confirm.setChecked(False)
        self.grip_sent = None
        self.single_axis = None
        self.single_pending = False
        self.single_ack.setChecked(False)
        for index in range(3):
            self.tabs.setTabVisible(index, mode != "grip")
        self.tabs.setTabVisible(5, mode == "grip")
        for t in self.tables:
            t.setEnabled(True)
        self.tabs.setTabEnabled(4, mode in ("grip", "sim"))
        self.tabs.setTabEnabled(2, mode != "grip")
        self.tabs.setCurrentIndex(dict(sim=0, play=2, read=3, grip=4)[mode])
        self.tabs.setTabEnabled(1, mode == "sim")
        self.tabs.setTabEnabled(0, mode == "sim")
        self.rec.send("new", mode)
        self.buffer = b""
        self.stderr = ""
        self.last_time = time.monotonic()
        self.msg("正在启动 " + MODES[mode])
        if mode == "grip":
            self.select(GRIP[0])
        self.render(dict(mode=mode, state="启动中", q={}, goal={}))
        if self.proc:
            self.proc.deleteLater()
        self.proc = p = QProcess(self)
        p.setWorkingDirectory(str(ROOT))
        if mode == "play":
            p.started.connect(lambda: self.send("axis", axis=self.axis))
        p.readyReadStandardOutput.connect(self.receive)
        p.readyReadStandardError.connect(self.errout)
        p.finished.connect(self.ended)
        p.errorOccurred.connect(
            lambda e: (
                self.msg("执行端启动失败 " + p.errorString(), True) if e == QProcess.FailedToStart else None
            )
        )
        if mode in ("read", "grip"):
            env = QProcessEnvironment()
            for key in ["HOME", "USER", "LANG", "LC_ALL", "LOGNAME"]:
                if key in os.environ:
                    env.insert(key, os.environ[key])
            env.insert("PATH", "/usr/bin:/bin")
            p.setProcessEnvironment(env)
            script = "gripper-env.sh" if mode == "grip" else "ros-env.sh"
            p.start("/bin/bash", [str(ROOT / script), mode])
        else:
            p.start(
                sys.executable,
                ["-u", "-m", "console.worker", mode] + ([str(self.path)] if mode == "play" else []),
            )

    def errout(self):
        self.stderr = (self.stderr + bytes(self.proc.readAllStandardError()).decode("utf8", "replace"))[
            -5000:
        ]

    def ended(self, *args):
        self.receive()
        self.errout()
        if self.quitting:
            self.close()
        elif self.nextmode and not (self.mode == "grip" and self.s.get("active")):
            mode, self.nextmode = self.nextmode, None
            self.launch(mode)
        else:
            self.nextmode = None
            self.modes.setEnabled(True)
            why = "执行端离线 · " + (self.stderr.strip().split("\n")[-1] or "通信中断")
            if self.mode == "grip" and self.s.get("active"):
                why = "失能未确认 · 执行端中断，请按现场应急流程处理"
            self.render(
                dict(q={}, goal={}, mode=self.mode, state="已锁定", reason=why, details=self.stderr)
            )
            self.msg(why, True)
            self.tabs.setCurrentIndex(3)
            self.rec.send("sample", self.s)

    def receive(self):
        self.buffer += bytes(self.proc.readAllStandardOutput())
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            try:
                s = json.loads(line)
            except ValueError:
                continue
            self.last_time = time.monotonic()
            self.rec.send("sample", s)
            if s.get("errors"):
                self.expected = False
                self.msg("  ·  ".join(s["errors"]), True)
            self.render(s)

    def pulse(self):
        if self.proc and self.proc.state() == QProcess.Running:
            self.send("beat")
            if time.monotonic() - self.last_time > 2:
                self.fresh.setText("执行端无响应")
                self.render_single(self.s)
                if self.mode == "grip" and self.s.get("active") and self.s.get("ready"):
                    self.msg("通信超时 · 失能未确认，请立即按现场应急流程处理", True)
        while True:
            try:
                k, a = self.rec.results.get_nowait()
            except queue.Empty:
                break
            if k == "book":
                self.book = a
                self.refresh_book()
                self.invalidate()
            else:
                self.msg(a, k == "error")

    def halt(self):
        self.jogging = False
        self.send("stop", why="软件停止")
        self.msg("当前无控制权，未操作设备" if self.mode == "read" else "已请求软件停止，请核对反馈", True)

    def eventFilter(self, obj, e):
        if (self.single_pending and e.type() == QEvent.ApplicationDeactivate):
            self.halt()
        if self.jogging and (
            e.type() in (QEvent.ApplicationDeactivate, QEvent.WindowDeactivate)
            or (e.type() == QEvent.FocusOut and obj in self.jogs)
        ):
            self.release()
        return False

    def closeEvent(self, e):
        if self.mode == "grip" and self.proc and self.proc.state() and (
            self.s.get("active") or self.s.get("busy") or self.grip_sent is not None
        ):
            e.ignore()
            if self.s.get("busy"):
                self.halt()
            self.tabs.setCurrentIndex(4)
            self.msg("请支撑双臂，执行整机收工后再关闭", True)
            return
        if self.proc and self.proc.state():
            e.ignore()
            self.quitting = True
            if self.proc.state() == QProcess.Starting:
                self.proc.started.connect(lambda: self.send("quit", why="关闭窗口"))
            self.send("quit", why="关闭窗口")
            return
        QApplication.instance().removeEventFilter(self)
        self.timer.stop()
        self.rec.send("quit")
        self.rec.join(2)
        e.accept()

    def axes(self):
        k = self.scope.currentIndex()
        if not k:
            return [self.axis]
        return [n for n in NAMES if k == 2 or n[:1] == self.axis[:1]]

    def invalidate(self, *args):
        self.expected = False
        self.ticket = None
        self.execute.setEnabled(False)
        self.review.setRowCount(0)
        self.summary.setText("等待预览 · 拖动仅改草稿")
        if self.mode == "sim":
            self.send("invalidate", axes=self.axes())

    def select(self, n, from_table=False):
        if self.mode == "grip" and (self.grip_sent is not None or self.s.get("busy")):
            return
        if self.mode == "grip" and self.s.get("ready") and (from_table or n in ARMS):
            self.tabs.setCurrentIndex(5)
        if (self.mode == "grip" and n in GRIP and not self.s.get("busy")
                and self.grip_side.currentIndex() != GRIP.index(n)):
            self.grip_side.setCurrentIndex(GRIP.index(n))
        if self.axis != n:
            self.release()
            self.axis = n
            if self.mode == "play":
                self.send("axis", axis=n)
            if not self.s.get("busy"):
                self.invalidate()
        j, i = divmod(NAMES.index(n), 8)
        self.tables[1 - j].clearSelection()
        self.tables[j].blockSignals(True)
        self.tables[j].selectRow(i)
        self.tables[j].blockSignals(False)
        self.chart.axis = self.view.axis = n
        self.editname.setText(str(MOTORS[n]["id"]) + "  " + MOTORS[n]["zh"])
        self.head.setText(self.editname.text())
        lo, hi = [show(n, v) for v in LIMITS[n]]
        self.range.setText(
            f"显示范围   {lo:.2f} ～ {hi:.2f} {unit(n)}" + ("   · 双指开口" if n in GRIP else "")
        )
        self.setvalue()
        if self.s:
            self.render(self.s, False)

    def setvalue(self):
        n = self.axis
        v = self.draft.get(n, 0)
        self.value.blockSignals(True)
        self.value.setSuffix(" " + unit(n))
        self.value.setValue(show(n, v))
        self.value.blockSignals(False)
        lo, hi = LIMITS[n]
        self.slider.blockSignals(True)
        self.slider.setValue(round(10000 * (v - lo) / (hi - lo)))
        self.slider.blockSignals(False)

    def edit(self, v):
        self.change(si(self.axis, v))

    def slide(self, i):
        lo, hi = LIMITS[self.axis]
        self.change(lo + (hi - lo) * i / 10000)

    def nudge(self, step):
        self.change(self.draft[self.axis] + si(self.axis, step))

    def change(self, v):
        if self.axis not in self.draft or self.mode != "sim":
            return
        self.draft[self.axis] = v
        self.setvalue()
        self.invalidate()
        self.render(self.s, False)

    def sync(self):
        if (
            self.mode != "sim"
            or not self.s.get("q")
            or self.s.get("busy")
        ):
            self.msg("请等待稳定、完整的实测反馈", True)
            return
        self.draft = self.s["q"].copy()
        self.setvalue()
        self.invalidate()
        self.msg("已同步稳定实测到草稿")

    def jog(self, sign):
        self.jogging = True
        self.send("jog", axes=[self.axis], sign=sign)

    def release(self):
        if self.jogging:
            self.jogging = False
            self.send("release", why="点动释放或失焦")

    def request(self, steps=None, back=False):
        self.invalidate()
        self.expected = True
        self.tabs.setCurrentIndex(0)
        self.send("preview", axes=self.axes(), steps=steps, back=back, duration=self.duration.value())

    def preview_draft(self):
        self.request([[self.draft, self.duration.value(), 0]])

    def run_plan(self):
        self.send("execute", ticket=self.ticket)
        self.expected = False
        self.execute.setEnabled(False)

    def show_plan(self, s):
        preview = s.get("preview")
        if not preview:
            if self.ticket:
                self.ticket = None
                self.review.setRowCount(0)
                self.execute.setEnabled(False)
                self.summary.setText("等待预览 · 拖动仅改草稿")
            return
        if not self.expected or self.ticket == s["ticket"]:
            return
        self.ticket = s["ticket"]
        self.demo_start = time.monotonic()
        self.summary.setText(
            f"限位与{'模拟' if self.mode == 'sim' else '现场'}路径通过  ·  {preview['duration']:.2f} s"
        )
        self.review.setRowCount(0)
        for k, (a, b, d, h) in enumerate(preview["segments"]):
            for n in a:
                i = self.review.rowCount()
                self.review.insertRow(i)
                for j, v in enumerate(
                    [f"{k + 1} / {MOTORS[n]['id']}", fmt(n, a[n]), fmt(n, b[n]), fmt(n, b[n] - a[n])]
                ):
                    item(self.review, i, j, v).setToolTip(f"{n}  {unit(n)} · {d:.2f} s + {h:.2f} s")
        self.execute.setEnabled(True)

    def store(self, measured):
        name = self.name.text().strip()
        if not name or name in self.book["poses"]:
            self.msg("请填写未使用的姿态名", True)
            return
        q = self.s["q"] if measured else self.draft
        if (
            self.mode != "sim"
            or self.s.get("busy")
            or set(q) not in (set(ARMS), set(NAMES))
        ):
            self.msg("姿态不完整或尚未稳定", True)
            return
        self.book["poses"][name] = q.copy()
        self.name.clear()
        self.refresh_book(name)
        self.persist()

    def persist(self):
        self.invalidate()
        self.rec.send("save", (self.posefile, json.loads(json.dumps(self.book))))

    def refresh_book(self, name=""):
        self.poses.clear()
        self.poses.addItems(self.book["poses"].keys())
        if name:
            self.poses.setCurrentText(name)
        self.steps.setRowCount(0)
        for i, (name, d, h) in enumerate(self.book["steps"]):
            self.steps.insertRow(i)
            item(self.steps, i, 0, name)
            for j, v in enumerate((d, h), 1):
                b = spin(0.05 if j == 1 else 0, 600, v, "")
                b.valueChanged.connect(lambda v, i=i, j=j: self.update_step(i, j, v))
                self.steps.setCellWidget(i, j, b)

    def update_step(self, i, j, v):
        self.book["steps"][i][j] = v
        self.steps.selectRow(i)
        self.persist()

    def load_pose(self):
        name = self.poses.currentText()
        if name and not self.s.get("busy"):
            self.draft = self.book["poses"][name].copy()
            self.invalidate()
            self.setvalue()
            self.tabs.setCurrentIndex(0)

    def delete_pose(self):
        name = self.poses.currentText()
        if any(step[0] == name for step in self.book["steps"]):
            self.msg("请先移除引用该姿态的帧", True)
        elif name:
            del self.book["poses"][name]
            self.refresh_book()
            self.persist()

    def add_step(self):
        name = self.poses.currentText()
        if name and len(self.book["steps"]) < 100:
            self.book["steps"].append([name, self.duration.value(), 0])
            self.refresh_book(name)
            self.steps.selectRow(self.steps.rowCount() - 1)
            self.persist()

    def move(self, delta):
        i = self.steps.currentRow()
        a = self.book["steps"]
        if i < 0 or not 0 <= i + delta < len(a):
            return
        if delta:
            a.insert(i + delta, a.pop(i))
        else:
            a.pop(i)
        self.refresh_book()
        self.steps.selectRow(min(i + delta, len(a) - 1))
        self.persist()

    def sequence(self, single):
        steps = self.book["steps"]
        if single:
            i = self.steps.currentRow()
            steps = steps[i : i + 1] if i >= 0 else []
        self.request([[self.book["poses"][n], d, h] for n, d, h in steps])

    def import_book(self):
        p = QFileDialog.getOpenFileName(self, "导入并替换姿态库", "", "JSON (*.json)")[0]
        if p:
            self.rec.send("import", p)

    def export_book(self):
        p = QFileDialog.getSaveFileName(self, "保存姿态库", "poses.json", "JSON (*.json)")[0]
        if p:
            self.rec.send("save", (p, json.loads(json.dumps(self.book))))

    def export(self):
        p = QFileDialog.getSaveFileName(self, "导出当前会话", "prime-log.zip", "ZIP (*.zip)")[0]
        if p:
            self.rec.send("export", p)

    def open_play(self, path=None):
        if not path:
            path = QFileDialog.getOpenFileName(self, "打开日志", "", "CSV (*.csv)")[0]
        if path:
            self.path = Path(path)
            self.switch("play")

    def seek(self, v):
        if "replay" in self.s:
            self.send("seek", t=self.s["replay"]["end"] * v / 100000)

    def render(self, s, append=True):
        self.s = s
        q, g = s["q"], s["goal"]
        rp = s.get("replay", {})
        busy = s.get("busy")
        mode = self.mode
        editable = mode == "sim"
        if mode == "sim" and q and not self.draft:
            self.draft = q.copy()
            self.setvalue()
        n = self.axis
        for w in self.editors:
            on = editable and not busy and bool(q)
            if w in [self.value, self.slider, self.minus, self.plus]:
                on = on and n in self.draft
            w.setEnabled(on)
        for w in self.jogs:
            if not self.jogging:
                w.setEnabled(bool(q) and not busy and (mode == "sim" ))
        self.back.setEnabled(bool(s.get("home") and not busy))
        self.render_grip(s)
        self.render_single(s)
        self.show_plan(s)
        self.owner.setText(s.get("ownership", "无控制权"))
        self.state.setText(s["state"])
        self.state.setToolTip(s.get("reason", ""))
        why = s.get("reason", "")
        if why and not s.get("errors"):
            self.msg(why, mode in ("read", "grip") or "锁定" in s["state"])
        elif mode == "grip" and (busy or self.notice.text().startswith("正在启动") or
                                 self.notice.text().startswith("原厂 16 轴 ·")):
            note = "单轴调节与双爪控制" if s.get("ready") and not busy else s["state"]
            if self.notice.text() != "原厂 16 轴 · " + note:
                self.msg("原厂 16 轴 · " + note)
        elif self.notice.text().startswith("正在启动") and (q or s.get("details")):
            self.msg(
                dict(
                    sim="模拟环境 · 不连接设备，拖动仅预览",
                    play="回放只读 · 不转发指令",
                    grip="原厂 16 轴 · 单轴调节与双爪控制",
                    read="ROS 只读 · 无命令发布",
                )[mode]
            )
        if s.get("event", "").startswith("预览过期"):
            self.msg(s["event"], True)
        age = s.get("age")
        self.fresh.setText(
            (f"反馈  {age * 1000:.0f} ms" if age is not None else "等待反馈")
            if mode in ("read", "grip")
            else (f"记录  {rp.get('t', 0):.2f} s" if rp else f"反馈  {len(q)} / 16")
        )
        names = " ".join(str(MOTORS[a]["id"]) for a in self.axes())
        if mode == "grip":
            names = str(MOTORS[n]["id"]) if self.tabs.currentIndex()==5 else ["18", "28", "18 28"][self.grip_side.currentIndex()]
        self.scopeinfo.setText(
            "请求 "
            + names
            + "\n"
            + ("模拟组 16 轴 · 未选轴保持实测" if mode == "sim" else "实际组 " + s.get("group", "待核验"))
        )
        self.stepinfo.setText("沿用调节页范围  ·  " + names)
        for j, t in enumerate(self.tables):
            self.bus[j].setText(f"can{j}   ·   " + s.get("buses", ["未知", "未知"])[j])
            t.horizontalHeaderItem(3).setText("草稿" if editable else "指令")
            for i, a in enumerate(NAMES[j * 8 : j * 8 + 8]):
                v = q.get(a)
                target = (self.draft if editable else g).get(a)
                err = g[a] - v if a in g and v is not None else None
                status = "未接入" if v is None else ("活动" if a in s.get("moving", []) else "反馈")
                if v is not None and not LIMITS[a][0] <= v <= LIMITS[a][1]:
                    status = "越界"
                if mode == "grip" and a in ARMS and v is not None:
                    status = "调节中" if a in s.get("moving", []) else "保持" if s.get("ready") else "反馈"
                if a in s.get("stale", []):
                    status = "断流"
                if s.get("diag", {}).get(a, {}).get("bits"):
                    status = "故障"
                conf = s.get("confirm", {}).get(a, "")
                if conf in ("失能未确认", "已确认失能"):
                    status = "未确认" if "未" in conf else "已失能"
                item(t, i, 2, fmt(a, v))
                item(t, i, 3, fmt(a, target), "#047b7a")
                item(t, i, 4, fmt(a, err), "#617489")
                color = {
                    "未接入": "#8697a5",
                    "活动": "#0077cd",
                    "反馈": "#098573",
                    "保持": "#637590", "调节中": "#0077cd",
                    "已失能": "#24775a",
                }.get(status, "#cb3c34")
                item(t, i, 5, status, color).setToolTip(conf or status)
        self.view.q = q
        self.view.draft = self.draft if editable else {}
        if s.get("preview") and self.expected and self.ticket == s["ticket"]:
            # Animate only the requested axes over a fresh measured background.
            elapsed = time.monotonic() - self.demo_start
            for a, b, d, h in s["preview"]["segments"]:
                if elapsed <= d + h:
                    break
                elapsed -= d + h
            if time.monotonic() - self.demo_start >= s["preview"]["duration"]:
                elapsed = d
            self.view.draft = {**q, **Plan.mix(a, b, min(1.0, elapsed / d))}
        self.view.update()
        self.val.setText(fmt(n, q.get(n)) + " " + unit(n) + "  /  指令 " + fmt(n, g.get(n)))
        d = s.get("diag", {}).get(n, {})

        def num(k, scale=1):
            return f"{d[k] * scale:.2f}" if k in d else "—"

        vel = num("velocity", 2000 if n in GRIP else 57.295779513)
        self.detail.setText(
            f"速度 {vel} {unit(n)}/s     反馈{'力' if n in GRIP else '力矩'} {num('effort')} {'N' if n in GRIP else 'Nm'}\n温度 {num('temp')} °C     故障位 {hex(int(d['bits'])) if 'bits' in d else '—'}     电机模式 {d.get('mode', '—')}"
        )
        self.passive.setText(
            (
                f"单指 {q[n] * 1000:.3f} mm  ·  被动指跟随同值"
                if n in GRIP and n in q
                else "—  表示当前数据源未提供"
            )
            + ("   ·   " + s.get("event", "") if rp else "")
        )
        t = rp.get("t", time.monotonic())
        if append:
            if self.samples and (t < self.samples[-1][0] or t - self.samples[-1][0] > 1):
                self.samples.clear()
            if not self.samples or t != self.samples[-1][0]:
                self.samples.append((t, q, g))
        self.chart.samples = [(a, b.get(n), c.get(n)) for a, b, c in self.samples if t - a <= 8.1]
        if rp and s.get("axis") == n:
            self.chart.samples = s.get("history", [])
        self.chart.update()
        for w in (self.scrub, self.toggle, self.speed, self.alert):
            w.setEnabled(bool(rp))
        self.playname.setText(self.path.name if rp else "选择一段记录开始回放")
        if rp:
            self.toggle.setText("暂停" if rp["playing"] else "播放")
            if not self.scrub.isSliderDown():
                self.scrub.setValue(round(t / max(0.00001, rp["end"]) * 100000))
            self.timeview.setText(
                f"{t:.3f} / {rp['end']:.3f} s    ·    {rp['index'] + 1} / {rp['count']} 帧"
            )
            self.playinfo.setText(rp["kind"] + "  ·  " + (s.get("event") or "历史数据，仅展示"))
            self.playdiag.setPlainText(
                "活动轴  "
                + ("  ".join(str(MOTORS[a]["id"]) for a in s.get("moving", [])) or "—")
                + f"\n事件标记  {rp['alerts']}\n"
                + "\n".join(f"{MOTORS[a]['id']}   {v}" for a, v in s.get("confirm", {}).items())
            )
        else:
            self.playinfo.setText("载入文件将退出当前模式")
            self.timeview.clear()
            self.playdiag.clear()
        text = (
            "当前模式  "
            + MODES[mode]
            + "\n请求轴  "
            + names
            + "\n"
            + s.get("details", "")
            + "\n"
            + why
            + "\n"
            + s.get("event", "")
        )
        text += "\n" + "\n".join(f"{MOTORS[a]['id']}   {v}" for a, v in s.get("confirm", {}).items())
        text += "\n" + explain(s.get("diagnostic"))
        if self.status.toPlainText() != text:
            self.status.setPlainText(text)
