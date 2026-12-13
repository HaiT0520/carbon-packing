"""Manage only a locally initiated vendor 16-axis session."""
import os
from pathlib import Path
import signal
import socket
import subprocess
import time
from .gripper import REPO, client, read_params
from .model import NAMES, require
from .diagnostics import motor_fault, tail


def idle():
    # safe_stop.sh is stack-wide. Refuse to share hardware with other launchers.
    for proc in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            args = proc.read_bytes().split(b"\0")[:5]
        except OSError:
            continue
        if any(Path(os.fsdecode(a)).name in ("ros2_control_node", "motion_server", "bridge_node",
                                            "move_controller_node") for a in args):
            raise ValueError("已有控制进程，请勿重复启动")
        require(b"ros2 launch lite_" not in b" ".join(args), "已有原厂工作区在运行")
    with socket.socket() as s:
        s.settimeout(.3)
        require(s.connect_ex(("127.0.0.1", 8765)) != 0, "8765 已使用，拒绝重复启动")


def move_ready(check, enable=False):
    import rclpy
    from move_msgs.msg import MoveStatus
    from std_srvs.srv import Trigger
    from rclpy.qos import qos_profile_sensor_data
    rclpy.init(args=[])
    node = rclpy.create_node("console_move_check", enable_rosout=False)
    try:
        data = []
        node.create_subscription(MoveStatus, "/lite_move_controller/status", data.append,
                                 qos_profile_sensor_data)
        end = time.monotonic() + 60
        def spin():
            check()
            require(time.monotonic() < end, "等待原厂 Move 超时")
            rclpy.spin_once(node, timeout_sec=.1)
        def wait_for(states):
            count = 0
            data.clear()
            while count < 2:
                spin()
                while data:
                    m = data.pop(0)
                    require(m.state_name not in ("ERROR", "FAULT", "SUSPENDED"), m.state_name + " · " + getattr(m, "state_detail", ""))
                    ready = (m.state_name in states and m.bridge_authorized
                             and m.bridge_active_source == "lite_move_controller"
                             and m.bridge_mode == 2)
                    if ready:
                        require(len(m.joint_names) == 16 and set(m.joint_names) == set(NAMES),
                                "原厂 Move 未接管全部 16 轴")
                    count = count + 1 if ready else 0
        wait_for({"STANDBY"})
        if enable:
            srv = node.create_client(Trigger, "/lite_move_controller/enable")
            while not srv.service_is_ready():
                spin()
            check()
            fut = srv.call_async(Trigger.Request())
            while not fut.done():
                spin()
            require(fut.result().success, "原厂 enable 被拒绝 · " + fut.result().message)
            wait_for({"DWELL", "RUNNING", "TRACKING"})
    finally:
        node.destroy_node()
        rclpy.shutdown()


class Stack:
    def __init__(self, directory, cancel, progress):
        self.directory, self.cancel, self.progress = directory, cancel, progress
        self.jobs = {}
        self.hardware_size = 0
        self.motor_fault = ""

    def check(self):
        self.cancel()
        if "hardware" in self.jobs:
            log = self.directory / "hardware.log"
            if log.exists():
                size = log.stat().st_size
                if size != self.hardware_size and not self.motor_fault:
                    self.motor_fault = motor_fault(tail(log))
                    self.hardware_size = size
            require(not self.motor_fault, self.motor_fault)
        for stage, job in self.jobs.items():
            require(job.poll() is None, f"{stage} 退出，检查现场与驱动日志")

    def launch(self, stage, script):
        self.check()
        env = os.environ.copy()
        if stage == "mcp":
            # The vendor server uses dcpolicy, mcp and uvicorn from the local user site.
            env.pop("PYTHONNOUSERSITE", None)
        with (self.directory / (stage + ".log")).open("ab") as output:
            return subprocess.Popen(["/bin/bash", str(script)], cwd=REPO, env=env, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT, start_new_session=True)

    def start(self, base, handoff, params):
        require(not self.jobs, "本会话已启动")
        require(os.environ.get("ROS_AUTOMATIC_DISCOVERY_RANGE") == "LOCALHOST"
                and os.environ.get("ROS_DOMAIN_ID") == "18", "本机 ROS 域不匹配")
        require((base / handoff["credentials_location"]).is_file(), "缺本地 MCP 鉴权文件")
        require(all((REPO / "tools" / name).is_file() for name in
                    ("wait_stack_ready.sh", "safe_stop.sh")), "缺原厂启停工具")
        from move_msgs.msg import MoveStatus  # check dependencies before activation
        from std_srvs.srv import Trigger
        import rclpy
        idle()
        def launch(part):
            self.jobs[part] = self.launch(part, base / f"scripts/start_gripper_{part}.sh")
        self.progress("16 轴硬件启动中")
        launch("hardware")
        waiter = self.launch("ready", REPO / "tools/wait_stack_ready.sh")
        try:
            while waiter.poll() is None:
                self.check()
                time.sleep(.1)
            require(waiter.returncode == 0, "原厂控制器未就绪")
        finally:
            if waiter.poll() is None:
                os.killpg(waiter.pid, signal.SIGTERM)
        self.progress("等待 Move 待命")
        launch("move")
        move_ready(self.check)
        self.progress("核对原厂 MCP")
        launch("mcp")
        end = time.monotonic() + 60
        while True:
            self.check()
            require(time.monotonic() < end, "等待 MCP 超时")
            with socket.socket() as s:
                s.settimeout(.2)
                if s.connect_ex(("127.0.0.1", 8765)) == 0:
                    break
            time.sleep(.15)
        api = client(base, handoff)
        require(read_params() == params, "运行配置与交付不符")
        status = api.call("get_status", {})["status"]
        require(status["armed"] is False and not status.get("plan"), "已有其他 MCP 操作者")
        self.progress("原厂 enable · 16 轴")
        move_ready(self.check, enable=True)
        return api

    def shutdown(self):
        require(self.jobs, "没有本窗口启动的硬件")
        mcp = self.jobs.get("mcp")
        if mcp and mcp.poll() is None:
            try:
                mcp.send_signal(signal.SIGINT)
            except OSError:
                pass
        with (self.directory / "stop.log").open("ab") as output:
            proc = subprocess.run(["/bin/bash", str(REPO / "tools/safe_stop.sh"), "-y",
                                   "--disable-motors"], cwd=REPO, stdin=subprocess.DEVNULL,
                                  stdout=output, stderr=subprocess.STDOUT)
        log = (self.directory / "hardware.log").read_text(errors="replace")
        exited = all(p.poll() is not None for p in self.jobs.values())
        acknowledged = (proc.returncode == 0 and exited and log.count("运行期已失能电机（8 台）") == 2
                        and all(f"Successful 'shutdown' of hardware 'Lite{s}Arm'" in log
                                for s in ("Left", "Right")))
        if exited:
            self.jobs.clear()
        return acknowledged
