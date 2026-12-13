from pathlib import Path
from unittest.mock import Mock
from console.diagnostics import report, explain, latest_failure
from console.grip_worker import Session
from console.gui import Window

FAULT = "实测关节越界，禁止接管/继续运动：right_elbow_pitch=-0.011122，范围 [0.000000, 2.356199]；请核对姿态和标定"


def test_vendor_detail_and_units(tmp_path):
    (tmp_path/"move.log").write_text("[node] [ERROR] [123] [lite_move_controller]: 进入 FAULT：" + FAULT)
    d = report("FAULT", tmp_path)
    assert "ID 24" in d["title"] and "0.64°" in d["title"]
    assert "0.00～135.00°" in d["advice"]
    assert FAULT in d["original"]
    assert d["source"] == str(tmp_path/"move.log")
    assert "越界" not in report("MCP 配置不匹配", tmp_path)["title"]


def test_no_other_sessions_or_unknown_inference(tmp_path):
    assert report("FAULT", tmp_path)["original"] == "FAULT"
    assert "未明确" not in report("FAULT")["title"]
    assert "原因仍不明确" in report("FAULT")["advice"]
    assert "CAN 接口" in report("Interface 'can0' is not up")["title"]
    assert "停止结果" in report("MCP 停止未确认")["title"]


def test_retains_cause_through_shutdown(tmp_path):
    s = Session(lambda _:None, lambda:None, tmp_path)
    s.folder = tmp_path
    s.stack = Mock(jobs={"hardware":True})
    def shutdown():
        s.stack.jobs.clear()
        return True
    s.stack.shutdown.side_effect = shutdown
    s.fail(ValueError(FAULT))
    s.action(dict(op="shutdown", generation=0, confirmed=True))
    assert "越界" in s.packet()["diagnostic"]["title"]
    assert s.state == "驱动已报告失能"
    assert s.fault == FAULT


def test_panel_displays_full_cause(app, monkeypatch):
    monkeypatch.setattr(Window, "launch", lambda *a:None)
    w = Window()
    try:
        w.mode = "grip"
        w.ticket = None
        d = report(FAULT)
        s = dict(mode="grip", state="驱动已报告失能", reason="FAULT", diagnostic=d,
                 q={}, goal={}, generation=1, ready=False, active=False, spent=True, note="已完成收工")
        w.render(s)
        assert "ID 24" in w.grip_notice.text()
        assert "处理建议" in w.grip_log.toPlainText()
        assert FAULT in w.grip_log.toPlainText()
        assert "驱动已报告失能" in w.grip_log.toPlainText()
        assert not w.grip_go.isEnabled()
        assert "原厂信息" in w.status.toPlainText()
    finally:
        w.close()


def test_previous_generic_counters(tmp_path):
    from console.diagnostics import LEGACY_COUNTERS
    (tmp_path/"move.log").write_text("臂 'right' 保持基准偏离实测 0.195 rad > 0.150 rad")
    d = report(LEGACY_COUNTERS,tmp_path)
    assert "保持偏差" in d["title"] and "0.195" in d["original"]
    assert "抢占" not in d["title"]


def test_driver_stall_during_startup(tmp_path):
    import pytest
    from console.vendor_stack import Stack
    from console.diagnostics import motor_fault
    log = tmp_path/"hardware.log"
    line = "[lite_driver]: 关节 'right_shoulder_roll'（can_id=22）**电机固件报出故障**：fault_bits=0x10 [堵转过载]，温度=47.0°C。"
    stack = Stack(tmp_path, lambda:None, lambda msg:None)
    stack.jobs["hardware"] = Mock(poll=lambda:None)
    log.write_text(line.replace("0x10","0x00"))
    stack.check()
    log.write_text(line + "\n[bridge] [MOTOR_FAULT]")
    with pytest.raises(ValueError,match="堵转过载"):
        stack.check()
    d=report("停止请求或界面失联", tmp_path)
    assert "ID 22" in d["title"] and "0x10" in d["title"] and "47.0°C" in d["original"]
    assert d["source"] == str(log)
    log.write_text("")
    with pytest.raises(ValueError,match="堵转过载"):
        stack.check()
    assert not motor_fault("NO FAULTS")
    assert motor_fault("[MOTOR_FAULT]")


def test_delayed_driver_fault_updates_lock(tmp_path):
    from console.vendor_stack import Stack
    s=Session(lambda x:None, lambda:None,tmp_path)
    s.folder=tmp_path
    s.stack=Stack(tmp_path,lambda:None,lambda text:None)
    s.stack.jobs={"hardware":Mock(poll=lambda:None)}
    s.fail(ValueError("单轴跟随停滞"))
    s.monitor_locked()
    assert "停滞" in s.fault
    (tmp_path/"hardware.log").write_text("关节 'right_shoulder_roll'（can_id=22）电机固件报出故障：fault_bits=0x10 [堵转过载]，温度=80.0°C。")
    s.monitor_locked()
    assert "堵转过载" in s.fault and "ID 22" in s.fault and not s.ready
