"""Pure validation of vendor MCP joint plans and Move feedback. No control I/O."""
import math


class PlanWatch:
    def __init__(self, status, now, max_age):
        self.commands = status["counters"]["commands"]
        self.frames = self._frames(status)
        self.updated = now
        self.max_age = max_age
        self.max_duration = status["limits"]["max_duration_s"]
        self.duration = None
        self.tracking = self.advanced = self.complete = False

    @staticmethod
    def _frames(status):
        down = status.get("downstream") or {}
        value = down.get("counters", {}).get("frames_published")
        if (not down.get("available") or not down.get("authorized")
                or down.get("active_source") != "lite_move_controller"
                or down.get("saturated_joints") or type(value) is not int or value < 0):
            raise ValueError("Missing or invalid Move feedback")
        return value

    def acknowledge(self, receipt):
        # move_joints_linear returns MotionSession.status, not AgentRuntime.status.
        plan = receipt.get("plan") or {}
        duration = plan.get("duration_s")
        if (self.duration is not None or not receipt.get("armed")
                or receipt.get("mode") != "joints" or plan.get("kind") != "joint_linear"
                or plan.get("dof") != 16 or receipt["counters"]["commands"] != self.commands + 1
                or not isinstance(duration, (float, int)) or not math.isfinite(duration)
                or not 0 < duration <= self.max_duration):
            raise ValueError("Unexpected MCP plan receipt")
        self.duration = duration

    def observe(self, status, now):
        if (self.duration is None or self.complete or not status.get("armed")
                or status.get("mode") != "joints" or status["counters"]["commands"] != self.commands + 1):
            raise ValueError("Unexpected plan state")
        frames = self._frames(status)
        if frames < self.frames or not 0 <= now - self.updated < self.max_age:
            raise ValueError("Move feedback stale or counters reset")
        if frames > self.frames:
            self.frames, self.updated, self.advanced = frames, now, True
        state = status["downstream"]["state"]
        if state in ("RUNNING", "TRACKING"):
            self.tracking = True
        elif state != "DWELL" or self.tracking:
            raise ValueError("Lost tracking")
        plan = status["plan"]
        if plan is None:
            if not (self.tracking and self.advanced):
                raise ValueError("Missing Move execution evidence")
            self.complete = True
        elif (plan["kind"] != "joint_linear" or plan["dof"] != 16
              or plan["duration_s"] != self.duration or not 0 <= plan["progress"] <= 1):
            raise ValueError("Plan changed")
