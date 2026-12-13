"""Explain vendor failures without changing any control decision or limit."""
import json
import math
from pathlib import Path
import re
from .model import MOTORS

NUMBER = r"([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)"
LIMIT = re.compile(r"(\w+)=" + NUMBER + r"，范围\s*\[" + NUMBER + r",\s*" + NUMBER + r"\]")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def tail(path):
    try:
        with Path(path).open("rb") as f:
            f.seek(max(0, f.seek(0, 2)-65536))
            return ANSI.sub("", f.read().decode("utf8", "replace"))
    except OSError:
        return ""


MOTOR_FAULT = re.compile(
    r"关节\s*'([\w]+)'[^\n]*?can_id=(\d+)[^\n]*?fault_bits=(0x[0-9a-fA-F]+)\s*"
    r"\[([^\]\n]+)\](?:，温度=([\d.]+)°C)?"
)


def motor_fault(log):
    """The driver names the motor, while the bridge only reports a group fault."""
    for hit in MOTOR_FAULT.finditer(log):
        if int(hit[3], 16):
            return hit[0]
    if "[MOTOR_FAULT]" in log:
        return "桥报告电机固件故障 [MOTOR_FAULT]"
    return ""


LEGACY_COUNTERS = "原厂拒帧、限位、过期或控制权变化"


def report(reason, folder=None):
    original = str(reason)
    source = "执行端反馈"
    # Read only this session's logs. Never associate an old run with a new failure.
    if folder and any(x in original for x in ("FAULT", "ERROR", "SUSPENDED", "Move", "enable", "控制器未就绪", "hardware 退出")):
        for file in ("move.log", "hardware.log"):
            lines = tail(Path(folder)/file).splitlines()
            candidates = [l for l in lines if "进入 FAULT：" in l or "进入 ERROR：" in l
                          or ("Interface '" in l and "not up" in l)]
            if candidates:
                original = re.sub(r"^.*?\]:\s*", "", candidates[-1])
                source = str(Path(folder)/file)
                break
    hardware = Path(folder)/"hardware.log" if folder else None
    issue = motor_fault(tail(hardware)) if hardware else ""
    issue = issue or motor_fault(original)
    if issue:
        hit = MOTOR_FAULT.search(issue)
        title = "驱动报告电机故障"
        if hit:
            name = MOTORS.get(hit[1], {}).get("zh", hit[1])
            title = f"{name} ID {hit[2]} · {hit[4]} {hit[3]}"
        advice = ("不要反复使能或加力。支撑双臂，确认整机失能并按现场流程隔离动力。"
                  "请现场人员核对负载、支撑物干涉、线缆和关节机构，排除原因并按原厂流程确认后再重连。")
        return dict(title=title, original=issue, advice=advice, source=str(hardware or source))
    title = str(reason)
    advice = "保持双臂支撑，核对下面的原厂信息。若原因仍不明确，保留日志并联系维护人员，勿重复使能。"
    match = LIMIT.search(original)
    if "实测关节越界" in original and match and match[1] in MOTORS:
        axis = MOTORS[match[1]]
        value, low, high = map(float, match.groups()[1:])
        if all(math.isfinite(v) for v in (value, low, high)):
            factor, unit = (2000, "mm") if axis["unit"] == "m" else (180/math.pi, "°")
            v, lo, hi = (x*factor for x in (value, low, high))
            excess = max(lo-v, v-hi, 0)
            title = f'{axis["zh"]} ID {axis["id"]} 越界 {excess:.2f}{unit}'
            advice = (f"实测 {v:.2f}{unit}，当时范围 {lo:.2f}～{hi:.2f}{unit}。\n"
                      "先确认整机失能并按现场流程隔离动力、支撑双臂，再核对该关节姿态。"
                      "反复发生时检查零点标定和机械限位。仅凭此报错无法区分姿态变化与零点偏差。"
                      "不要扩大限位或随意修改零点来消除报错。")
    elif "not up" in original or ("CAN" in original and "DOWN" in original):
        title = "CAN 接口未启动"
        advice = ("确认控制进程已退出、整机已失能后，在终端执行\n"
                  "sudo bash ~/Projects/lite_hackthon_repo/tools/can_up.sh apply --no-scan\n"
                  "确认 can0、can1 均为 UP，再按现场启动流程操作。")
    elif "失能未确认" in original or "停止未确认" in original:
        title = "停止结果尚未确认"
        advice = "不要再次使能。保持双臂支撑，使用现场急停与断电流程核实设备状态，保留停机日志。"
    elif "使能后 MCP 状态同步超时" in original or original == "原厂 Move 未就绪或未 enable · STANDBY":
        title = "使能后未确认 MCP 就绪"
        advice = ("Move 已响应使能，但 MCP 未及时确认运行状态。先查看下方收工结果，保持双臂支撑，"
                  "确认整机失能后可在「双爪」页重新勾选并重连。若反复出现，请保留同次会话的 move.log 和 mcp.log，"
                  "检查状态反馈与控制器授权。无需调整关节限位。")
    elif "原厂 Move 已回到待命" in original:
        title = "运行期间 Move 返回待命"
        advice = "已锁定操作。核对现场与控制权，支撑双臂并正常收工，确认失能后检查本次 Move 日志。"
    elif original == LEGACY_COUNTERS:
        title = "单轴运行中断，原记录未区分各项计数"
        advice = "请查看同次会话的 Move 日志和关节实测记录。该旧版提示不能单独证明控制权被抢占。"
        if folder:
            log = Path(folder)/"move.log"
            clues = [line for line in tail(log).splitlines() if "保持基准偏离实测" in line]
            if clues:
                title = "单轴运行中断，同次记录有保持偏差"
                original += "\n" + clues[-1].split("[lite_move_controller]: ")[-1]
                source = str(log)
                advice = "核对负载、线缆、支撑和机械干涉。不要重复执行中断的目标或提高力矩。"
    elif "Move 保护限幅" in original or "单轴跟随停滞" in original:
        title = original.split(" 实测 ")[0] + (" · 原厂保护限幅" if "Move 保护限幅" in original else " · 跟随停滞")
        advice = ("停止该方向的动作。支撑双臂并确认失能后，检查负载、线缆、支撑物干涉和关节行程。"
                  "不要加力或反复尝试原目标。如空载无干涉仍在同一位置停住，请让现场人员核对驱动和机构。")
    elif any(k in original for k in ("单轴跟随", "未向目标方向", "偏离保持", "退出跟踪", "关节饱和")):
        title = "单轴运动或保持反馈异常"
        advice = "停止调节并核对现场状态。支撑双臂，确认整机失能后检查负载、线缆、干涉及零点。保留本次目标和实测记录，不要加大步长重试。"
    elif any(k in original for k in ("no-follow", "接触", "contact", "力矩")):
        title = "运动或负载反馈异常"
        advice = "停止该段动作。确认失能后检查夹爪是否接触物体、卡线或受阻，检查原厂反馈。不要按端点误差验收继续执行。"
    elif any(k in original for k in ("已有", "已使用", "占用", "控制权", "SUSPENDED")):
        title = "控制会话冲突或控制权变化"
        advice = "确认是否已有其他调试窗口或原厂控制程序。使用原控制窗口正常收工，避免强杀进程或重复启动。"
    elif any(k in original for k in ("过期", "不新鲜", "超时", "反馈异常", "失联")):
        title = "通信或反馈超时"
        advice = "先核对停止和失能状态，再检查机器人供电、CAN、USB 连接及系统负载。查看日志中的具体超时对象，恢复稳定反馈后重新启动。"
    elif any(k in original for k in ("交付校验", "配置不匹配", "配置与交付不符", "运行配置")):
        title = "控制配置与交付版本不一致"
        advice = "检查最近修改的配置文件，恢复已验证的完整交付版本。不要只改校验文件来跳过检查。"
    return dict(title=title, original=original, advice=advice, source=source)


def explain(d):
    if not d:
        return ""
    return (d["title"] + "\n\n处理建议\n" + d["advice"]
            + "\n\n原厂信息\n" + d["original"] + "\n\n来源\n" + d["source"])


def latest_failure(root):
    # History is always shown separately and explicitly labelled.
    paths = sorted((Path(root)/"logs").glob("*-grip/events.jsonl"), reverse=True)
    for path in paths[:20]:
        for line in reversed(tail(path).splitlines()):
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("reason"):
                diagnostic = event.get("diagnostic")
                if (not diagnostic or event["reason"] in (LEGACY_COUNTERS, "停止请求或界面失联")
                        or (event["reason"] == "原厂 Move 未就绪或未 enable · STANDBY"
                                       and diagnostic.get("title") == event["reason"])):
                    sibling = Path(root)/"logs"
                    candidates = sorted(p for p in sibling.glob("*-vendor")
                                        if str(p) in event.get("details", ""))
                    diagnostic = report(event["reason"], candidates[0] if candidates else None)
                return ("历史故障 · " + path.parent.name + "\n非当前实时状态\n\n"
                        + explain(diagnostic) + "\n\n当时停机状态\n"
                        + event.get("state", "") + "\n" + event.get("note", ""))
    return "暂无已记录的故障。"
