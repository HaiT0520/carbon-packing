"""Read-only ROS diagnostic adapter."""
from .model import NAMES, ARMS, MOTORS, number, require

def joint_values(m, wall, last, age):
    names = list(m.name)
    stamp = m.header.stamp
    require(0 <= stamp.nanosec < 10**9, "时间戳非法")
    ns = stamp.sec * 10**9 + stamp.nanosec
    require(ns > max(last, 0) and 0 <= wall - ns <= age * 1e9, "反馈时间戳过期、重复或超前")
    require(len(names) == len(set(names)) and len(names) == len(m.position), "轴名重复或长度不符")
    require(len(m.velocity) in (0, len(names)) and len(m.effort) in (0, len(names)), "速度或力矩长度错误")
    require(set(names) & set(NAMES) in (set(NAMES), set(ARMS)), "缺少关节或仅有单爪")
    q, diag = {}, {}
    for i, n in enumerate(names):
        v = number(m.position[i])
        d = {}
        if len(m.velocity):
            d["velocity"] = number(m.velocity[i])
        if len(m.effort):
            d["effort"] = number(m.effort[i])
        if n in MOTORS:
            q[n] = v
            diag[n] = d
    return q, diag, ns


class Bridge:
    def __init__(self, wire, config):
        self.w, self.cfg = wire, config
        self.safety, self.q, self.diag = {}, {}, {}
        self.invalid = ""
        self.state = "只读"
        self.ns = 0
        self.status = self.source = None
        self.received = self.status_time = self.source_time = None
        wire.bridge = self

    def joints(self, m, now, wall, trusted=True):
        try:
            require(trusted, "非唯一或非指定 /joint_states 发布者")
            self.q, self.diag, self.ns = joint_values(
                m, wall, self.ns, self.cfg["display_age_s"]
            )
            self.received = now
            self.invalid = ""
        except Exception as ex:
            self.invalid = str(ex)
            self.q = self.diag = {}

    def safety_event(self, m, now):
        self.safety[m.source] = (m.level, m.flags, m.message)

    def report(self, m, now):
        self.status = m
        self.status_time = now

    def arbitration(self, m, now):
        self.source = m
        self.source_time = now

    def fresh(self, stamp, now):
        return stamp is not None and 0 <= now - stamp <= self.cfg["display_age_s"]

    def poll(self, now):
        self.w.pump(now)

    def summary(self, now):
        b = self.status
        age = None if self.received is None else max(0, now - self.received)
        why = ""
        if not why and self.safety:
            why = " / ".join(
                f"{k} {hex(f)} {msg}" for k, (level, f, msg) in self.safety.items() if level or f
            )
        if not why and b and (b.safety_flags or b.safety_level):
            why = "桥接保护 " + b.safety_level_name
        if not why and self.invalid:
            why = self.invalid
        group = (
            ", ".join(str(MOTORS[n]["id"]) if n in MOTORS else n for n in b.joint_names)
            if b and b.joint_names
            else "未知"
        )
        info = [
            self.state,
            "仅监看，不发送指令",
            "域 " + str(self.cfg.get("domain", "—")) + " · LOCALHOST",
            "实际组 " + group,
        ]
        info.append("JointState 发布者 " + (getattr(self.w, "publisher", "") or "未发现"))
        if not self.cfg.get("joint_publisher"):
            info.append("未指定可信 JointState 节点，拒用补全值")
        if b:
            info.extend(
                [
                    f"{b.protocol_name} / {b.mode_name} · {b.active_controller}",
                    "当前源 " + (b.active_source or "无") + " · 允许 " + ", ".join(b.source_names),
                    "保护 " + b.safety_level_name + " · " + hex(b.safety_flags),
                    "拒绝 " + str(b.rejected_commands) + " " + b.last_reject_reason,
                ]
            )
        if not self.fresh(self.status_time, now):
            info.append("缺新鲜 get_status")
        if not self.fresh(self.source_time, now):
            info.append("缺新鲜 source_status")
        elif self.source:
            info.append("仲裁 " + self.source.state_name + " " + self.source.last_reject_reason)
        info.extend(f"{k}  level {l}  {hex(f)}  {m}" for k, (l, f, m) in self.safety.items())
        stale = list(self.q) if not self.fresh(self.received, now) else []
        return dict(
            state=self.state,
            reason=why,
            age=age,
            details="\n".join(filter(None, info)),
            group=group,
            ownership="无控制权", stale=stale, buses=["无诊断", "无诊断"],
        )

    def close(self):
        self.w.close()
