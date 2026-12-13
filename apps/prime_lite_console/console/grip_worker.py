"""Dedicated 16-axis session. No ROS or network activity on screen entry."""
from datetime import datetime
import fcntl
import json
import os
import queue
import threading
import time

from .model import ARMS, GRIP, MOTORS, number, require, show, si, unit
from .single_axis import Geometry, Refused, arm_motion
from .records import DATA
from .gripper import Grippers, SIDES, profile, sequence
from .vendor_stack import Stack
from .diagnostics import report


class Session:
    def __init__(self, emit, cancelled, root=DATA):
        self.emit, self.cancelled, self.root = emit, cancelled, root
        self.stack = self.grip = self.lock = None
        self.ready = self.busy = self.closed = False
        self.generation = 0
        self.attempted = False
        self.last = {}
        self.note = "当前离线 · 启动后双臂会同时使能"
        self.state = "未启动"
        self.records = []
        self.event = ""
        self.fault = ""
        self.folder = None
        self.geometry = None
        self.single = None
        self.diagnostic = {}

    def packet(self):
        active = bool(self.stack and self.stack.jobs)
        return dict(mode="grip", q={}, goal={}, state=self.state, busy=self.busy,
                    group="16 轴" if self.ready else "待核验",
                    active=active, spent=self.attempted, ready=self.ready,
                    can_start=self.stack is None and not (self.busy or self.closed or self.ready),
                    reason=self.fault, note=self.note, diagnostic=self.diagnostic,
                    single=self.single, generation=self.generation, event=self.event, results=self.records,
                    ownership="原厂 Move · 16 轴" if self.ready else "未接管",
                    buses=["MCP 反馈" if self.ready else "未核验"] * 2,
                    details="16 轴配置 · 11–18 / 21–28\n" + self.note + "\n" + str(self.folder or ""),
                    final=self.closed) | self.last

    def progress(self, text):
        self.state = text
        self.emit(self.packet())

    def observe(self, q, age, state, move):
        phases, goals = {}, {}
        for side, n in zip(SIDES, GRIP):
            cmd = state["command"][side]
            phases[side] = cmd["phase"]
            if self.grip.own and cmd["phase"] == "moving":
                goals[n] = number(cmd["target_m"])
        if self.single and self.busy and self.grip.own:
            goals[self.single["axis"]] = self.single["target"]
        self.last = dict(q=q, goal=goals, age=age, phases=phases, move=move,
                         moving=list(goals), diag={n: {"effort": v} for n,v in self.grip.effort.items()})
        self.emit(self.packet())

    def record(self, result):
        if result["endpoint_accepted"]:
            self.records = self.records[:-1]
        self.records = self.records + [result.copy()]
        self.event = json.dumps(result, ensure_ascii=False)
        self.emit(self.packet())

    def activate(self):
        require(self.stack is None and not self.closed, "上次控制会话尚未确认收工")
        self.attempted = True
        self.folder = None
        self.records = []
        self.last = {}
        self.event = ""
        base, h, params = profile()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = (self.root / "vendor.lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("已有其他窗口占用控制会话") from exc
        self.folder = self.root / "logs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f-vendor")
        self.folder.mkdir(parents=True)
        self.stack = Stack(self.folder, self.cancelled, self.progress)
        self.note = "正在启动固定配置，双臂须有支撑"
        api = self.stack.start(base, h, params)
        self.grip = Grippers(api, params, self.observe, self.stack.check)
        self.note = "原厂已响应使能，正在核对 MCP 状态和 16 轴反馈"
        self.grip.startup_sample(self.progress)
        self.stack.check()
        self.ready = True
        self.state = "16 轴就绪"
        self.note = "原厂已接管 · 双臂保持 · 未下发开口目标"

    def release_session(self):
        # Keep the diagnostic, log path and generation until the next confirmed attempt.
        require(not self.stack or not self.stack.jobs, "原厂进程仍在运行")
        self.stack = self.grip = self.geometry = None
        if self.lock is not None:
            self.lock.close()
            self.lock = None

    def shutdown(self):
        self.ready = False
        self.last = {}
        if self.stack and self.stack.jobs:
            self.note = "等待原厂停机，保持双臂支撑"
            self.progress("整机收工中")
            ok = self.stack.shutdown() and not self.stack.jobs
            self.state = "驱动已报告失能" if ok else "失能未确认"
            self.note = ("两组各 8 台驱动报告失能，逐轴反馈仍需现场核对" if ok else
                         "失能未确认，请按现场应急流程处理并检查日志")
            if ok:
                self.release_session()
            else:
                self.fault = self.note + " · " + self.fault

    def move_single(self, c):
        require(self.ready and self.grip and self.stack.jobs, "原厂 16 轴未就绪")
        axis = c["axis"]
        require(axis in MOTORS and set(c) == {"op", "generation", "confirmed", "axis", "value", "issued"},
                "需要唯一有效的关节和目标")
        require(0 <= time.monotonic()-number(c["issued"]) <= 2, "单轴请求过期")
        value = number(c["value"])
        target = si(axis, value)
        self.records = []
        self.event = ""
        self.single = dict(axis=axis, target=target)
        title = f'{MOTORS[axis]["id"]} {MOTORS[axis]["zh"]}'
        self.note = f"{title} · 检查关节限位及路径自碰撞"
        self.progress("单轴预检")
        try:
            if self.geometry is None:
                self.geometry = Geometry()
            self.grip.check()
            self.grip.sample()
            start = self.grip.q.copy()
            self.single["start"] = start[axis]
            self.single["samples"] = self.geometry.check(start, axis, target, self.cancelled)
            require(time.monotonic()-self.grip.measured_at <= self.grip.max_age, "预检后反馈已过期")
            self.cancelled()
            if axis in ARMS and abs(target-start[axis])/.1 > 30:
                raise Refused("超过原厂单段时间，请缩小调节量")
        except Refused as exc:
            self.note = f"{title} · 未执行 · {exc}"
            self.state = "单轴预检拒绝"
            self.event = self.note
            return
        self.note = f"{title} → {value:.2f} {unit(axis)} · 其余轴保持"
        self.progress("单轴调节中")
        if axis in GRIP:
            side = SIDES[GRIP.index(axis)]
            def recheck():
                self.geometry.check(self.grip.q, axis, target, self.cancelled)
                require(time.monotonic()-self.grip.measured_at <= self.grip.max_age, "预检后反馈已过期")
            self.grip.run(sequence(side, value, False), self.record, preflight=recheck)
            outcome = "端点中止 · 空载验收" if self.records[-1]["endpoint_accepted"] else "原厂 done"
        else:
            arm_motion(self.grip, axis, target, start, self.geometry)
            outcome = "原厂轨迹结束"
        self.grip.sample()
        measured = show(axis, self.grip.q[axis])
        self.single["measured"] = self.grip.q[axis]
        self.state = "双臂保持"
        self.note = f"{title} · {outcome} · 目标 {value:.2f}，实测 {measured:.2f} {unit(axis)}"
        self.event = self.note

    def action(self, c):
        op = c["op"]
        require(c.get("generation") == self.generation and c.get("confirmed") is True,
                "旧请求或缺少现场确认")
        require(op in ("start16", "grip", "single", "shutdown"), "未知操作")
        if op == "start16":
            require(self.stack is None and not (self.busy or self.ready or self.closed),
                    "上次控制会话尚未确认收工，禁止重复启动")
        self.generation += 1
        self.busy = True
        self.single = None
        if op != "shutdown":
            self.fault = ""
            self.diagnostic = {}
        try:
            if op == "start16":
                self.activate()
            elif op == "single":
                self.move_single(c)
            elif op == "shutdown":
                self.shutdown()
            else:
                require(self.ready and self.grip, "原厂 16 轴未就绪")
                legs = sequence(c["side"], c["gap"], c["cycle"])
                self.records = []
                self.event = ""
                self.note = "按原厂斜坡运行，双爪按左、右顺序执行"
                self.progress("空载开合中")
                self.grip.run(legs, self.record)
                self.last["goal"] = {}
                self.note = ("含原厂端点中止 · 按空载精度验收，详见记录" if any(
                    r["endpoint_accepted"] for r in self.records) else "原厂 done · MCP 已停止")
                self.state = "双臂保持"
        except Exception as exc:
            if isinstance(exc, InterruptedError) and op in ("grip", "single") and self.grip and not self.grip.own:
                self.software_stop()
                return
            self.fail(exc)
            if op == "start16":
                if self.stack and self.stack.jobs:
                    self.shutdown()
                else:
                    self.release_session()
                    self.state = "启动检查未通过"
                    self.note = "本次未启动硬件，请排查原因并核对现场后重连"
        finally:
            self.busy = False

    def fail(self, exc):
        self.ready = False
        self.last = {}
        self.state = "会话锁定"
        self.fault = str(exc) or type(exc).__name__
        if self.grip and self.grip.uncertain:
            self.fault = "MCP 停止未确认，请按现场应急流程处理 · " + self.fault
        self.diagnostic = report(self.fault, self.folder)
        if "fault_bits=" in self.diagnostic.get("original", "") and "失能未确认" not in self.fault and "停止未确认" not in self.fault:
            self.fault = self.diagnostic["title"]
        self.note = "必须核对现场状态 · 未确认整机失能"

    def monitor_locked(self):
        # The driver may report a motor fault later while Move is holding.
        # Keep observing hardware warnings without issuing control commands.
        if self.stack and self.stack.jobs and self.fault and not self.stack.motor_fault:
            try:
                self.stack.check()
            except ValueError as exc:
                if self.stack.motor_fault:
                    self.fail(exc)

    def software_stop(self):
        self.generation += 1
        if self.grip and self.grip.own and not self.grip.uncertain:
            self.grip.stop()
        if self.ready:
            self.state = "双臂保持"
            self.note = "MCP 已停止 · 16 轴仍使能"
        self.last["goal"] = {}
        self.last["moving"] = []
        self.single = None


def main():
    inbox, outbox = queue.Queue(), queue.Queue(8)
    cancel, quit_now = threading.Event(), threading.Event()
    beat = [time.monotonic()]

    def read():
        try:
            buf = b""
            while chunk := os.read(0, 65536):
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    c = json.loads(line)
                    if c["op"] == "beat":
                        beat[0] = time.monotonic()
                    elif c["op"] == "quit":
                        return
                    elif c["op"] == "stop":
                        cancel.set()
                    else:
                        inbox.put(c)
        finally:
            quit_now.set()
            cancel.set()

    def write():
        try:
            while True:
                packet = outbox.get()
                if packet is None:
                    return
                print(json.dumps(packet, allow_nan=False), flush=True)
        except Exception:
            quit_now.set()
            cancel.set()

    def emit(packet):
        if outbox.full():
            try:
                outbox.get_nowait()
            except queue.Empty:
                pass
        outbox.put_nowait(packet)

    def check():
        if time.monotonic() - beat[0] > 2:
            quit_now.set()
        if cancel.is_set() or quit_now.is_set():
            raise InterruptedError("停止请求或界面失联")

    s = Session(emit, check)
    threading.Thread(target=read, daemon=True).start()
    writer = threading.Thread(target=write, daemon=True)
    writer.start()
    try:
        while not quit_now.is_set():
            try:
                if cancel.is_set():
                    s.software_stop()
                    cancel.clear()
                check()
                try:
                    cmd = inbox.get(timeout=.1)
                except queue.Empty:
                    cmd = None
                check()
                if cmd and cmd.get("generation") == s.generation:
                    s.action(cmd)
                elif s.ready:
                    s.grip.sample()
                else:
                    s.monitor_locked()
            except InterruptedError:
                if s.ready:
                    s.software_stop()
            except Exception as exc:
                s.fail(exc)
            emit(s.packet())
    finally:
        try:
            s.software_stop()
        finally:
            s.shutdown()
        s.closed = True
        emit(s.packet())
        try:
            outbox.put(None, timeout=.5)
        except queue.Full:
            pass
        writer.join(.5)


if __name__ == "__main__":
    main()
