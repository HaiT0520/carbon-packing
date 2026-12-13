"""Single-target manual moves. All motor commands go through the vendor MCP."""
import math
import time
import xml.etree.ElementTree as ET
from copy import deepcopy
from collections import deque

import numpy as np

from .gripper import REPO, profile
from .model import NAMES, ARMS, GRIP, MOTORS, number, require, show, unit

SCALE = 0.2  # fraction of vendor joint speed, never used for grippers


class Refused(ValueError):
    """Preflight only. No motion submitted."""


class Geometry:
    def __init__(self):
        import pinocchio as pin
        self.pin = pin
        base, _, _ = profile()
        path = base / "config/gripper/robot.urdf"
        workspace = REPO / "lite_ws"
        share = workspace / "install/lite_description/share"
        srdf = workspace / "src/lite_moveit2/config/lite_000_asm.srdf"
        self.model = m = pin.buildModelFromUrdf(str(path))
        self.data = m.createData()
        self.names = tuple(n.removesuffix("_passive_joint") for n in list(m.names)[1:])
        require(set(self.names) == set(NAMES) and m.nq == len(self.names), "原厂关节模型不一致")
        # Both elbow links lack collision elements. Include their vendor visual meshes
        # for non-adjacent links without changing the delivered URDF or any vendor pair.
        xml = ET.parse(path)
        added = set()
        for link in xml.findall("link"):
            name = link.get("name")
            if name.endswith("_elbow_pitch_link") and link.find("collision") is None:
                shape = deepcopy(link.find("visual"))
                shape.tag = "collision"
                material = shape.find("material")
                if material is not None:
                    shape.remove(material)
                link.append(shape)
                added.add(name)
        adj = {frozenset((j.find("parent").get("link"), j.find("child").get("link")))
               for j in xml.findall("joint")}
        g = pin.buildGeomFromUrdfString(m, ET.tostring(xml.getroot(), encoding="unicode"),
                                        pin.GeometryType.COLLISION, package_dirs=[str(share)])
        g.addAllCollisionPairs()
        pin.removeCollisionPairs(m, g, str(srdf))
        for pair in list(g.collisionPairs):
            links = frozenset(m.frames[g.geometryObjects[i].parentFrame].name
                              for i in (pair.first, pair.second))
            if links & added and links in adj:
                g.removeCollisionPair(pair)
        require(len(g.collisionPairs) > 0, "没有可用碰撞对")
        self.geom, self.gdata = g, pin.GeometryData(g)

    def check(self, q, axis, target, cancel):
        m = self.model
        a = np.array([number(q[n]) for n in self.names])
        b = a.copy()
        for i, n in enumerate(self.names):
            if axis == n:
                b[i] = number(target)
            for typ, v in (("实测", a[i]), ("目标", b[i])):
                if not m.lowerPositionLimit[i] <= v <= m.upperPositionLimit[i]:
                    lo, hi = show(n, m.lowerPositionLimit[i]), show(n, m.upperPositionLimit[i])
                    raise Refused(f"{MOTORS[n]['zh']} ID {MOTORS[n]['id']} {typ} {show(n,v):.3f}{unit(n)}"
                                  f" 超出配置范围 {lo:.2f}～{hi:.2f}{unit(n)}")
        step = .00025 if axis in GRIP else math.radians(.1)
        count = max(1, math.ceil(abs(target-q[axis])/step))
        for i in range(count+1):
            if i % 16 == 0:
                cancel()
            pose = a if i == 0 else b if i == count else a + (b-a)*(i/count)
            if self.pin.computeCollisions(m, self.data, self.geom, self.gdata, pose, True):
                self.pin.computeCollisions(m, self.data, self.geom, self.gdata, pose, False)
                pair = next(pair for pair, result in zip(self.geom.collisionPairs, self.gdata.collisionResults)
                            if result.isCollision())
                names = [self.geom.geometryObjects[k].name for k in (pair.first, pair.second)]
                raise Refused("路径自碰撞 · " + " / ".join(names))
        return count + 1


def counters(status):
    m = status["counters"]
    d = status["downstream"]["counters"]
    return {"MCP 轨迹过期": m["expired"], "MCP 控制周期错误": m["tick_errors"],
            "MCP 拒绝命令": m["rejects"], "Move 拒帧": d["frames_rejected"],
            "Move 保护限幅": d["limit_clamped"]}


def check_counters(status, initial, commands, details):
    current = counters(status)
    changes = [f"{name} {before}→{current[name]}" for name, before in initial.items()
               if before != current[name]]
    actual = status["counters"]["commands"]
    if actual != commands:
        changes.append(f"MCP 命令计数异常，预期 {commands}，收到 {actual}")
    if changes:
        raise ValueError(details + " · " + "，".join(changes))


class ArmProgress:
    """Detect a stalled arm during a ramp, without resending or modifying the target."""
    def __init__(self, start, target):
        self.sign = 1 if target > start else -1
        self.samples = deque()

    def check(self, now, reference, measured, details):
        self.samples.append((now, reference, measured))
        while len(self.samples) > 1 and self.samples[1][0] <= now - .5:
            self.samples.popleft()
        first, old_ref, old_q = self.samples[0]
        # 0.05 rad is the deployed Move max_joint_step_rad. Require sustained
        # lack of progress, not tracking precision, while the plan advances.
        if (now-first >= .5 and self.sign*(reference-measured) >= .05
                and self.sign*(reference-old_ref) >= .025
                and self.sign*(measured-old_q) < math.radians(.1)):
            raise ValueError(f"{details} · 单轴跟随停滞，参考 {math.degrees(reference):.2f}°，"
                             f"{now-first:.2f} 秒内未明显向目标移动")


def arm_motion(g, axis, target, start, geometry):
    """Exactly one named target. Never replay a stale 16-element vector."""
    require(axis in ARMS and not g.own and not g.uncertain, "单轴控制权异常")
    status = g.status
    require("joint_linear" in status["interfaces"], "原厂关节接口不可用")
    limits = status["limits"]
    speed = number(limits["joint_rad_s"])
    require(0 < speed <= .5, "原厂关节速度配置不符")
    duration = max(.5, abs(target-start[axis])/(speed*SCALE))
    if duration > number(limits["max_duration_s"]):
        raise Refused("超过原厂单段时长，请缩小本次调节量")
    name = f"{MOTORS[axis]['zh']} ID {MOTORS[axis]['id']}"
    initial = counters(status)
    commands = status["counters"]["commands"]
    frames = status["downstream"]["counters"]["frames_published"]
    previous_timeout = getattr(g.api, "timeout", None)
    if previous_timeout is not None:
        g.api.timeout = .5
    try:
        g.cancel()
        g.own = True
        armed = g.call("arm", confirm=True)["status"]
        require(armed["armed"] is True and not armed.get("plan") and not armed.get("planning"),
                "原厂 arm 未确认或已有轨迹")
        g.sample()
        check_counters(g.status, initial, commands, name)
        require((target-start[axis])*(target-g.q[axis]) > 0, "实测已到达或越过目标，请重新同步")
        start = g.q.copy()
        geometry.check(start, axis, target, g.cancel)
        require(time.monotonic()-g.measured_at <= g.max_age, "检查后反馈已过期")
        g.cancel()
        sent = g.call("move_joints_linear", named={axis: target}, speed_scale=SCALE,
                      duration_s=duration)["status"]
        plan = sent["plan"]
        require(sent["armed"] and plan["kind"] == "joint_linear" and plan["dof"] == 16,
                "原厂轨迹确认异常")
        duration = number(plan["duration_s"])
        require(0 < duration <= limits["max_duration_s"], "原厂轨迹时长异常")
        end = time.monotonic() + duration + 2
        finished = None
        running = False
        progress = ArmProgress(start[axis], target)
        last_frame_time = time.monotonic()
        last_frames = frames
        while True:
            g.sample(joint_plan=True)
            status = g.status
            details = f"{name} 实测 {show(axis,g.q[axis]):.2f}°，目标 {show(axis,target):.2f}°"
            check_counters(status, initial, commands+1, details)
            require(status["mode"] == "joints", details + " · MCP 已退出关节控制模式")
            down = status["downstream"]
            if down["state"] in ("RUNNING", "TRACKING"):
                running = True
            elif running:
                raise ValueError("单轴执行期间原厂 Move 已退出跟踪")
            current = down["counters"]["frames_published"]
            if current > last_frames:
                last_frame_time = time.monotonic()
                last_frames = current
            require(time.monotonic()-last_frame_time <= g.max_age, "原厂 Move 下发帧反馈超时")
            require(time.monotonic()-g.measured_at <= g.max_age, "运动反馈已过期")
            require(not down.get("saturated_joints"), "原厂报告关节饱和")
            geometry.check(g.q, axis, g.q[axis], g.cancel)
            reference = start[axis] + (target-start[axis]) * (status["plan"]["progress"] if status["plan"] else 1)
            require(abs(g.q[axis]-reference) <= .2, details + " · 单轴跟随偏差超过原厂指令前置量")
            progress.check(g.measured_at, reference, g.q[axis], details)
            require(all(abs(g.q[n]-start[n]) <= .15 for n in ARMS if n != axis),
                    "非选中关节偏离保持姿态")
            now = time.monotonic()
            require(now < end, "等待单轴轨迹结束超时")
            if not status["plan"]:
                finished = finished or now
                if now-finished >= .25:
                    require(running and current > frames,
                            "原厂 Move 未确认执行，请检查授权和控制帧")
                    require((target-start[axis])*(g.q[axis]-start[axis]) > 0,
                            details + " · 实测未向目标方向变化，请检查关节反馈和负载")
                    return g.q[axis]
            else:
                require(finished is None and status["plan"]["duration_s"] == duration,
                        "原厂轨迹已被替换")
            g.sleep(.04)
    finally:
        try:
            g.stop()
        finally:
            if previous_timeout is not None:
                g.api.timeout = previous_timeout
