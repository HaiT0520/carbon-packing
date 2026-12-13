"""Jazzy read-only transport."""

import json
import os
import yaml
from .bridge import Bridge
from .model import ROOT, require, number

FIELDS = json.loads((ROOT / "ros_fields.json").read_text(encoding="utf8"))


def check_contract(classes):
    for path, spec in FIELDS.items():
        if path not in classes:
            continue
        cls = classes[path]
        parts = (
            [(cls, spec)]
            if "fields" in spec
            else [(cls.Request, spec["request"]), (cls.Response, spec["response"])]
        )
        for t, d in parts:
            fields = t.get_fields_and_field_types()
            require(all(fields.get(k) == v for k, v in d["fields"].items()), "接口字段变化 " + path)
            for k, v in d["constants"].items():
                require(getattr(t, k, None) == v, "接口枚举变化 " + path + " " + k)


class Wire:
    def __init__(self, node, cfg):
        import rclpy
        from rclpy.qos import qos_profile_sensor_data, QoSProfile, ReliabilityPolicy, DurabilityPolicy
        from sensor_msgs.msg import JointState
        from robstride_msgs.msg import SafetyStatus, SourceStatus
        from robstride_msgs.srv import GetBridgeStatus

        check_contract(
            {
                "sensor_msgs/msg/JointState": JointState,
                "robstride_msgs/msg/SafetyStatus": SafetyStatus,
                "robstride_msgs/msg/SourceStatus": SourceStatus,
                "robstride_msgs/srv/GetBridgeStatus": GetBridgeStatus,
            }
        )
        self.rclpy, self.node, self.cfg = rclpy, node, cfg
        self.Get = GetBridgeStatus
        self.check_at = self.ask_at = 0
        self.future = None
        self.publisher = ""
        self.gid = None
        self.query = node.create_client(GetBridgeStatus, "/lite_bridge/get_status")
        safety = QoSProfile(
            depth=64, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL
        )
        node.create_subscription(JointState, "/joint_states", self.joints, qos_profile_sensor_data)
        node.create_subscription(SafetyStatus, "/safety_status", self.safety, safety)
        node.create_subscription(
            SourceStatus, "/lite_bridge/source_status", self.arbitration, qos_profile_sensor_data
        )

    def joints(self, m, info):
        gid = getattr(info, "publisher_gid", None)
        if isinstance(info, dict):
            gid = info.get("publisher_gid")
        origin_ok = gid is None or bytes(gid) == self.gid
        self.bridge.joints(
            m, self.now, self.node.get_clock().now().nanoseconds, self.gid is not None and origin_ok
        )

    def safety(self, m):
        self.bridge.safety_event(m, self.now)

    def arbitration(self, m):
        self.bridge.arbitration(m, self.now)

    def pump(self, now):
        self.now = now
        if now >= self.check_at:
            self.check_at = now + 0.5
            endpoints = self.node.get_publishers_info_by_topic("/joint_states")
            names = [x.node_namespace.rstrip("/") + "/" + x.node_name for x in endpoints]
            self.publisher = ", ".join(names)
            self.gid = bytes(endpoints[0].endpoint_gid) if names == [self.cfg["joint_publisher"]] else None
            if self.gid is None:
                self.bridge.invalid = "JointState 发现 " + (self.publisher or "无") + "，需唯一白名单来源"
        if now >= self.ask_at and self.future is None and self.query.service_is_ready():
            self.ask_at = now + self.cfg["status_period_s"]
            self.requested = now
            self.future = self.query.call_async(self.Get.Request())
        for _ in range(8):
            self.rclpy.spin_once(self.node, timeout_sec=0.0)
        if self.future is not None and self.future.done():
            f, self.future = self.future, None
            self.bridge.report(f.result(), self.requested)

    def close(self):
        self.node.destroy_node()
        self.rclpy.shutdown()


def connect(mode):
    require(mode == "read", "仅限只读")
    import rclpy

    cfg = yaml.safe_load((ROOT / "site.yaml").read_text(encoding="utf8"))
    cfg["domain"] = os.environ["ROS_DOMAIN_ID"]
    require(number(cfg["display_age_s"]) > 0 and number(cfg["status_period_s"]) > 0, "检查诊断时间配置")
    rclpy.init(args=[])
    node = rclpy.create_node("prime_lite_console_" + str(os.getpid()))
    return Bridge(Wire(node, cfg), cfg)
