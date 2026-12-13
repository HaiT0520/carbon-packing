"""Absolute-time cubic trajectories, immutable selection and fresh-origin replanning."""

import math
from .model import NAMES, LIMITS, number, require, si, fk
import numpy as np


def simulated_start():
    values = (-18, -57, 10, -48, 15, 4, -8, 28, -12, 57, -10, 43, -12, -4, 7, 34)
    return {n: si(n, v) for n, v in zip(NAMES, values)}


def sim_limits():
    return {n: [*LIMITS[n], si(n, 60), si(n, 180)] for n in NAMES}


def sim_path(plan):
    # A coarse visual demonstrator, deliberately isolated from real protection.
    for start, end, d, h in plan.segments:
        samples = max(1, math.ceil(max(abs(start[n] - end[n]) for n in start) * 20))
        for i in range(1 + samples):
            p = fk(plan.mix(start, end, i / samples))
            if (
                np.linalg.norm(p["left_gripper_tip_middle_link"] - p["right_gripper_tip_middle_link"])
                < 0.055
            ):
                return False
    return True


class Plan:
    def __init__(self, q, selection, steps, limits, check, stretch=False):
        self.group = tuple(q)
        self.axes = tuple(selection)
        require(
            self.axes and len(set(self.axes)) == len(self.axes) and set(self.axes) <= q.keys(),
            "请求轴不属于反馈组",
        )
        require(1 <= len(steps) <= 100, "请选择 1–100 个姿态")
        self.segments = []
        self.duration = 0.0
        start = q.copy()
        for pose, d, h in steps:
            d, h = number(d), number(h)
            require(0 < d <= 600 and 0 <= h <= 600, "运动或停留时间不合法")
            require(set(self.axes) <= pose.keys() and pose.keys() <= set(NAMES), "姿态与请求轴不匹配")
            end = start.copy()
            for n in start:
                lo, hi, v, a = map(number, limits[n])
                require(lo < hi and v > 0 and a > 0, "限制参数无效 " + n)
                if n in self.axes:
                    end[n] = number(pose[n])
                require(lo <= number(start[n]) <= hi and lo <= end[n] <= hi, "超限 " + n)
                dist = abs(end[n] - start[n])
                needed = max(1.5 * dist / v, math.sqrt(6 * dist / a))
                if stretch:
                    d = max(d, needed)
                require(d >= needed, "速度或加速度超限，请延长时长 " + n)
            self.segments.append((start, end, d, h))
            self.duration += d + h
            start = end
        require(check(self) is True, "路径未通过 · 碰撞风险或工作区检查缺失")

    @staticmethod
    def mix(start, end, u):
        s = u * u * (3 - 2 * u)
        return {n: v + (end[n] - v) * s for n, v in start.items()}

    def at(self, t):
        t = max(0.0, t)
        for a, b, d, h in self.segments:
            if t < d:
                return self.mix(a, b, t / d)
            if t < d + h:
                return b.copy()
            t -= d + h
        return self.segments[-1][1].copy()

    def describe(self):
        return dict(
            axes=self.axes,
            group=self.group,
            duration=self.duration,
            segments=[
                [{n: a[n] for n in self.axes}, {n: b[n] for n in self.axes}, d, h]
                for a, b, d, h in self.segments
            ],
        )


class Engine:
    def __init__(self, mode, now, bridge=None, replay=None):
        require(mode in ("sim", "play", "read"), "未知模式")
        self.mode = mode
        self.bridge = bridge
        self.play = replay
        self.q = simulated_start() if mode == "sim" else {}
        self.goal = self.q.copy()
        self.diag = {}
        self.home = None
        self.pending = self.plan = None
        self.jog = False
        self.state = "就绪" if mode == "sim" else "只读"
        self.event = ""
        self.reason = ""
        self.last = self.beat = now
        self.ticket = 0
        self.done = False
        self.closing = False

    def cancel(self, why, now):
        self.pending = self.plan = None
        self.jog = False
        self.reason = why
        self.event = ""
        if self.play:
            self.play.running = False
        if self.mode == "sim":
            self.goal = self.q.copy()
            self.state = "已停止 · 模拟保持"
            self.diag = {}
        self.beat = now

    def build(self, cmd, now):
        require(self.mode == "sim", "只读模式拒绝运动")
        require(not self.plan, "执行中，不能改动")
        axes = tuple(cmd["axes"])
        q, limits, check = self.q, sim_limits(), sim_path
        if cmd.get("back"):
            require(self.home and self.home[0] == axes, "无本次范围起点")
            steps = [[self.home[1], cmd["duration"], 0]]
        else:
            steps = cmd["steps"]
        return Plan(q, axes, steps, limits, check, True)

    def command(self, c, now):
        op = c["op"]
        if op == "beat":
            self.beat = now
            return
        if op in ("stop", "quit", "release"):
            if op != "release" or self.jog:
                self.cancel(c.get("why", "软件停止"), now)
            if op == "quit":
                self.closing = True
            return
        require(not self.closing, "正在退出")
        if self.play:
            if op == "axis" and c["axis"] in NAMES:
                self.play.axis = c["axis"]
            elif op == "seek":
                self.play.seek(c["t"])
            elif op == "speed":
                require(c["speed"] in (0.25, 0.5, 1, 2, 4, 8), "无效倍速")
                self.play.speed = c["speed"]
            elif op == "toggle":
                if self.play.i == len(self.play.frames) - 1:
                    self.play.seek(0)
                self.play.running = not self.play.running
                self.reason = ""
            elif op == "alert":
                self.play.next_alert()
            else:
                raise ValueError("回放禁止控制")
            return
        require(self.mode == "sim", "只读模式禁止控制")
        require(not self.plan, "运动中请先停止")
        if op == "invalidate":
            self.pending = None
            self.event = ""
            return
        if op == "preview":
            self.pending = None
            plan = self.build(c, now)
            self.ticket += 1
            self.pending = (c, plan, now)
            self.event = "路径检查通过"
            return
        if op == "jog":
            require(len(c["axes"]) == 1 and c["sign"] in (-1, 1), "点动只允许单轴")
            n = c["axes"][0]
            q, limits = self.q, sim_limits()
            dist, d = si(n, 30), 2.0
            lo, hi = limits[n][:2]
            c["steps"] = [[{n: max(lo, min(hi, q[n] + c["sign"] * dist))}, d, 0]]
            plan = self.build(c, now)
        else:
            require(op == "execute" and self.pending and c.get("ticket") == self.ticket, "请重新预览")
            c, _, stamp = self.pending
            self.pending = None
            ttl = 60
            require(0 <= now - stamp <= ttl, "预览过期，请重新检查")
            plan = self.build(c, now)
        if not c.get("back"):
            self.home = (plan.axes, plan.segments[0][0].copy())
        self.plan = plan
        self.jog = op == "jog"
        self.pending = None
        self.start = None
        self.state = "点动" if self.jog else "执行中"
        self.event = self.reason = ""

    def tick(self, now):
        dt = max(0, now - self.last)
        self.last = now
        if self.plan and now - self.beat > 0.6:
            self.cancel("界面心跳丢失", now)
        extra = {}
        if self.play:
            extra = self.play.tick(dt)
            self.state = "回放中" if self.play.running else "已暂停"
        if self.bridge:
            self.bridge.poll(now)
            self.q, self.diag = self.bridge.q, self.bridge.diag
        if self.plan:
            if self.start is None:
                self.start = now
            elapsed = now - self.start
            self.goal = self.plan.at(elapsed)
            finished = elapsed >= self.plan.duration
            self.diag = {
                n: dict(velocity=(v - self.q[n]) / max(dt, 1e-6)) for n, v in self.goal.items()
            }
            self.q = self.goal.copy()
            if finished:
                self.plan = None
                self.jog = False
                self.state = "已到达 · 保持"
                self.diag = {}
        if self.bridge:
            extra = self.bridge.summary(now)
        if self.pending and now - self.pending[2] > 60:
            self.pending = None
            self.event = "预览过期，请重新检查"
        if self.closing:
            self.done = True
        s = dict(
            mode=self.mode,
            q=self.q,
            goal=self.goal,
            diag=self.diag,
            state=self.state,
            event=self.event,
            reason=self.reason,
            busy=bool(self.plan),
            home=bool(self.home),
            ownership="本机模拟" if self.mode == "sim" else "无控制权",
            buses=["虚拟", "虚拟"] if self.mode == "sim" else ["历史", "历史"],
        )
        s.update(extra)
        if self.pending:
            s["ticket"] = self.ticket
            s["preview"] = self.pending[1].describe()
        return s
