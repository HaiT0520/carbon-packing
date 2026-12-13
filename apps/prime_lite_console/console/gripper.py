"""Fixed Prime Lite MCP client. No driver, actuator loop, or direct ROS motion commands."""
import hashlib
import importlib.util
import json
import math
import re
import time
from pathlib import Path

import yaml

from .model import GRIP, NAMES, ROOT, number, require

REPO = Path.home() / "Projects/lite_hackthon_repo"
PROBE = REPO / "lite_ws/src/lite_mcp_server/scripts/verify_gripper_on_robot.py"
SIDES = ("left", "right")
PARAMS = ("gripper_max_speed_m_s", "gripper_close_speed_m_s", "gripper_feedback_max_age_s")


def profile():
    cfg = yaml.safe_load((ROOT / "site.yaml").read_text(encoding="utf8"))
    base = Path(cfg["gripper_project"]).expanduser()
    directory = base / "config/gripper"
    manifest = json.loads((directory / "release-manifest.json").read_text())
    def verify(file, digest):
        require(hashlib.sha256(file.read_bytes()).hexdigest() == digest, "交付校验不符 " + file.name)
    for name in ("handoff.json", "settings.json", "motion_server.yaml", "robot.urdf", "calibration.yaml"):
        verify(directory / name, manifest["files"]["config/gripper/" + name])
    for part in ("hardware", "move", "mcp"):
        script = f"scripts/start_gripper_{part}.sh"
        verify(base / script, manifest["files"][script])
    for item in manifest["vendor_files_unchanged"]:
        if Path(item["path"]) == PROBE:
            verify(PROBE, item["sha256"])
            break
    else:
        raise ValueError("缺原厂 MCP 客户端校验")
    h = json.loads((directory / "handoff.json").read_text())
    p = yaml.safe_load((directory / "motion_server.yaml").read_text())["motion_server"]["ros__parameters"]
    require(h["status"] == "user_approved" and h["control_chain"] == "vendor_mcp"
            and h["mcp_url"] == "http://127.0.0.1:8765/mcp"
            and h["credentials_location"] == ".private/robot-mcp.env"
            and h["tool"] == "set_gripper" and h["feedback_tool"] == "get_gripper_state"
            and h["default_gap_mm"] == 5 and h["maximum_gap_mm"] == 94
            and h["motor_torque_limit_Nm"] == 0.25 and h["motor_current_limit_A"] == 1
            and h["empty_cycle_acceptance"]["total_gap_accuracy_mm"] == 5
            and p[PARAMS[0]] == p[PARAMS[1]] == h["finger_speed_m_s"] == 0.0125,
            "原厂双爪交付配置不匹配")
    return base, h, {key: p[key] for key in PARAMS}


def client(base, h):
    # The original probe is loaded only in the dedicated worker after confirmed startup.
    spec = importlib.util.spec_from_file_location("vendor_gripper_probe", PROBE)
    vendor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vendor)
    env = (base / h["credentials_location"]).read_text()
    m = re.fullmatch(r"""\s*(?:export\s+)?MCP_AUTH_TOKEN=(['"]?)([-a-zA-Z_0-9=.+/]+)\1\s*""", env)
    require(m, "本机 MCP 凭据格式不匹配")
    api = vendor.McpHttp(h["mcp_url"], token=m[2], timeout=15)
    api.initialize()
    return api


def read_params():
    """One read-only query in the vendor ROS environment, never the VR workspace."""
    import rclpy
    from rcl_interfaces.srv import GetParameters
    from rcl_interfaces.msg import ParameterType
    rclpy.init(args=[])
    node = rclpy.create_node("console_gripper_profile", enable_rosout=False)
    try:
        srv = node.create_client(GetParameters, "/motion_server/get_parameters")
        require(srv.wait_for_service(timeout_sec=2), "未发现原厂 motion_server 参数服务")
        fut = srv.call_async(GetParameters.Request(names=list(PARAMS)))
        rclpy.spin_until_future_complete(node, fut, timeout_sec=2)
        require(fut.done(), "读取运行参数超时")
        return {name: v.double_value for name, v in zip(PARAMS, fut.result().values, strict=True)
                if v.type == ParameterType.PARAMETER_DOUBLE}
    finally:
        node.destroy_node()
        rclpy.shutdown()


def sequence(side, gap, cycle):
    require(side in (*SIDES, "both") and type(cycle) is bool, "请选择左、右或双爪")
    require(0 <= number(gap) <= 94, "净开口范围 0–94 mm")
    return [(s, mm) for s in (SIDES if side == "both" else [side])
            for mm in ((5, 94, 5) if cycle else (gap,))]


class _Standby(ValueError):
    """The authorized Move source still reports standby on the MCP side."""


class Grippers:
    """One owner. Each leg is submitted once; progress comes from the vendor."""
    def __init__(self, api, params, observe, cancel, check_params=read_params, sleep=time.sleep):
        self.api, self.params, self.observe, self.cancel = api, params, observe, cancel
        self.check_params, self.sleep = check_params, sleep
        self.own = False
        self.uncertain = False

    def call(self, name, **args):
        if name != "stop":
            self.cancel()
        r = self.api.call(name, args)
        require(r.get("ok") is True, name + " 拒绝 " + str(r.get("reason", "")))
        return r

    def check(self):
        require(self.check_params() == self.params, "运行中的原厂开合速度或反馈配置与交付不符")
        self.cancel()

    def startup_sample(self, progress):
        """Only after ROS enable was acknowledged. Never resend enable or motion."""
        require(not self.own and not self.uncertain, "启动时 MCP 控制权异常")
        end = time.monotonic() + 2.0
        previous = getattr(self.api, "timeout", None)
        waiting = False
        timeout = "使能后 MCP 状态同步超时 · STANDBY"
        try:
            while True:
                self.cancel()
                remaining = end - time.monotonic()
                require(remaining > 0, timeout)
                if previous is not None:
                    self.api.timeout = min(previous, remaining)
                try:
                    status = self._checked_status(False)
                except _Standby:
                    if not waiting:
                        progress("等待 MCP 同步使能状态 · STANDBY")
                        waiting = True
                    self.sleep(min(.05, max(0, end-time.monotonic())))
                    continue
                require(time.monotonic() < end, "使能后 MCP 状态同步超时")
                break
        finally:
            if previous is not None:
                self.api.timeout = previous
        return self._read_feedback(status)

    def _checked_status(self, joint_plan):
        status = self.call("get_status")["status"]
        down = status.get("downstream") or {}
        state = str(down.get("state", "无反馈"))
        require(down.get("available") and down.get("authorized")
                and down.get("active_source") == "lite_move_controller",
                "原厂 Move 反馈不可用或控制权不符 · " + state)
        plan = status.get("plan")
        allowed = joint_plan and self.own and isinstance(plan, dict) and plan.get("kind") == "joint_linear"
        require(status.get("armed") is self.own and (not plan or allowed)
                and not status.get("planning"), "MCP 控制权不符或已有轨迹")
        if state == "STANDBY":
            raise _Standby("原厂 Move 已回到待命 · STANDBY")
        require(state in ("DWELL", "TRACKING", "RUNNING"), "原厂 Move 未就绪或未 enable · " + state)
        return status

    def sample(self, joint_plan=False):
        return self._read_feedback(self._checked_status(joint_plan))

    def _read_feedback(self, status):
        down = status["downstream"]
        requested = time.monotonic()
        j = self.call("get_joint_state")
        age = number(j["age_s"])
        require(0 <= age <= self.params[PARAMS[2]], "原厂关节反馈已过期")
        q = {n: number(j["joints"][n]["position"]) for n in NAMES}
        self.effort = {n: j["joints"][n]["effort"] for n in NAMES
                       if type(j["joints"][n].get("effort")) in (float, int)
                       and math.isfinite(j["joints"][n]["effort"])}
        state = self.call("get_gripper_state")
        for side, n in zip(SIDES, GRIP):
            q[n] = number(state["grippers"][side]["opening_m"])
        self.q, self.status = q, status
        self.measured_at = requested - age
        self.max_age = self.params[PARAMS[2]]
        self.observe(q, age, state, down["state"])
        return state

    def stop(self):
        if self.own:
            self.uncertain = True
            status = self.call("stop")["status"]
            require(status["armed"] is False and status["stopped"] is True, "MCP 停止未确认")
            self.own = self.uncertain = False

    def run(self, legs, record, preflight=None):
        require(not self.own and not self.uncertain, "请核对控制权")
        self.check()
        try:
            for side, mm in legs:
                if not self.own:
                    self.sample()
                    if preflight is not None:
                        preflight()
                    self.cancel()
                    self.own = True
                    require(self.call("arm", confirm=True)["status"]["armed"] is True, "原厂 arm 未确认")
                self.call("set_gripper", arm=side, opening_m=mm / 2000.0)
                deadline = time.monotonic() + 120  # scripts/test_grippers_mcp.py
                while True:
                    state = self.sample()
                    cmd = state["command"][side]
                    phase = cmd["phase"]
                    reason = str(cmd.get("aborted") or "")
                    measured = number(state["grippers"][side]["opening_m"]) * 2000
                    if phase != "moving":
                        entry = dict(side=side, target_mm=mm, measured_mm=measured,
                                     phase=phase, reason=reason, endpoint_accepted=False)
                        record(entry)
                    if phase == "done":
                        break
                    if phase == "aborted" and reason.startswith("endpoint ") and abs(measured-mm) <= 5:
                        self.stop()
                        record(dict(entry, endpoint_accepted=True))
                        break
                    require(phase == "moving", f"{side} · {phase} {reason}")
                    require(time.monotonic() <= deadline, "原厂未报告完成")
                    self.sleep(.2)
        finally:
            self.stop()
