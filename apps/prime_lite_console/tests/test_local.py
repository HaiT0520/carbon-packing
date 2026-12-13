import csv
import json
import os
import time
import zipfile
import pytest
import numpy as np
from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtTest import QTest
from console.model import ROOT, ARMS, NAMES, GRIP, IDS, show, fk, LIMITS
from console.motion import Engine, Plan, simulated_start, sim_limits
from console.records import Replay, validate_book
from console.gui import Window

FIX = ROOT / "fixtures"


def test_fk():
    cases = json.loads((FIX / "fk_cases.json").read_text())
    assert len(cases) == 3
    assert [round(show(n, cases[0]["position_si"][n]), 2) for n in GRIP] == [9.92, 15.60]
    err = [
        np.linalg.norm(fk(c["position_si"])[n] - v) for c in cases for n, v in c["expected_xyz_m"].items()
    ]
    print("FK max error (m)", max(err))
    assert len(err) == 30 and max(err) < 1e-6
    assert show(IDS[14], LIMITS[IDS[14]][1]) == 2.5
    assert show(IDS[24], LIMITS[IDS[24]][0]) == -2.5


@pytest.mark.parametrize(
    "file,count",
    [
        ("manual16", 2608),
        ("trace16", 510),
        ("trace14", 1691),
        ("dropout14", 1264),
        ("gap18", 223),
        ("gap28", 293),
    ],
)
def test_all_rows(file, count):
    path = FIX / (file + ".csv")
    p = Replay(path)
    assert len(p.frames) == count
    with path.open() as f:
        for r, s in zip(csv.DictReader(f), p.frames, strict=True):
            if file.startswith("gap"):
                n = IDS[int(file[-2:])]
                for k, col in [("q", "feedback_gap_mm"), ("goal", "command_gap_mm")]:
                    assert show(n, s[k][n]) == pytest.approx(float(r[col]))
            elif file == "dropout14":
                n = IDS[int(r["motor_id"])]
                assert s["q"][n] == float(r["pos_rad"]) and s["diag"][n]["mode"] == int(r["mode_state"])
            else:
                names = ARMS if file == "trace14" else NAMES
                assert s["q"] == {
                    n: float(r[("measured_" if file.startswith("trace") else "") + n]) for n in names
                }
                assert s["goal"] == (
                    {n: float(r["target_" + n]) for n in names} if file.startswith("trace") else {}
                )
    if file == "manual16":
        assert any(f["moving"] for f in p.frames)
    if file == "dropout14":
        p.next_alert()
        assert not p.running
        p.seek(99)
        assert set(p.tick(0)["stale"]) == set(ARMS[7:])
    e = Engine("play", 0, replay=p)
    for op in ["preview", "execute", "jog", "authorize"]:
        with pytest.raises(ValueError):
            e.command({"op": op}, 0)


def test_planner():
    q = simulated_start()
    n = NAMES[0]
    for bad in [float("nan"), float("inf"), 10, True]:
        with pytest.raises(ValueError):
            Plan(q, [n], [[{n: bad}, 2, 0]], sim_limits(), lambda p: True)
    with pytest.raises(ValueError, match="碰撞"):
        Plan(q, [n], [[q, 1, 0]], sim_limits(), lambda p: False)
    p = Plan(q, [n], [[{n: 0}, 2, 1], [q, 2, 0]], sim_limits(), lambda p: True)
    assert p.at(2.5)[n] == 0 and p.at(5) == q and p.at(1)[n] == pytest.approx(q[n] / 2)
    assert all(p.at(1)[a] == q[a] for a in NAMES[1:])
    e = Engine("sim", 0)
    e.command(dict(op="preview", steps=[[q, 1, 0]], axes=[n]), 0)
    with pytest.raises(ValueError, match="过期"):
        e.command(dict(op="execute", ticket=1), 61)
    e.command(dict(op="jog", axes=[n], sign=1), 0)
    e.tick(0.05)
    assert not e.tick(0.7)["busy"]
    with pytest.raises(ValueError):
        validate_book(dict(format="prime-si-v1", poses={"x": {n: 0}}, steps=[]))


def wait(pred, limit=4000):
    end = time.monotonic() + limit / 1000
    while time.monotonic() < end:
        QTest.qWait(25)
        if pred():
            return
    assert pred()


def snap(w, name):
    if os.getenv("PRIME_SHOTS"):
        assert w.grab().save(str(ROOT / "docs" / (name + ".png")))


def test_desktop_flow(app, tmp_path):
    w = Window()
    w.show()
    try:
        wait(lambda: len(w.s["q"]) == 16)
        assert w.width() <= 1366 and w.height() <= 730
        initial = w.s["q"].copy()
        w.syncbtn.click()
        w.name.setText("初始")
        w.store(True)
        for j, n in enumerate(NAMES):
            t = w.tables[j // 8]
            QTest.mouseClick(t.viewport(), Qt.LeftButton, pos=t.visualItemRect(t.item(j % 8, 0)).center())
            assert w.axis == n
            w.plus.click()
            assert show(n, w.draft[n] - initial[n]) == pytest.approx(0.5)
        assert w.s["q"] == initial
        w.select(IDS[14])
        w.value.setValue(-52)
        w.scope.setCurrentIndex(2)
        w.duration.setValue(0.6)
        w.name.setText("双臂微调")
        w.store(False)
        for name in ["双臂微调", "初始"]:
            w.poses.setCurrentText(name)
            w.add_step()
        w.steps.cellWidget(0, 2).setValue(0.1)
        w.sequence(False)
        wait(lambda: w.execute.isEnabled())
        assert w.review.rowCount() == 32
        snap(w, "console")
        w.execute.click()
        wait(lambda: w.s.get("busy"))
        wait(lambda: w.s["q"] == initial and not w.s["busy"])
        w.steps.selectRow(0)
        w.sequence(True)
        wait(lambda: w.execute.isEnabled())
        w.execute.click()
        wait(lambda: w.s.get("busy") and w.s["q"] != initial)
        w.stop.click()
        wait(lambda: not w.s["busy"])
        stopped = w.s["q"]
        QTest.qWait(120)
        assert w.s["q"] == stopped
        w.back.click()
        wait(lambda: w.execute.isEnabled())
        w.execute.click()
        wait(lambda: w.s["q"] == initial)
        w.scope.setCurrentIndex(0)
        QTest.mousePress(w.jogs[0], Qt.LeftButton)
        wait(lambda: w.s.get("busy"))
        app.sendEvent(w, QEvent(QEvent.WindowDeactivate))
        wait(lambda: not w.s["busy"])
        QTest.mouseRelease(w.jogs[0], Qt.LeftButton)
        assert len(json.loads(w.posefile.read_text())["steps"]) == 2
        w.open_play(FIX / "trace16.csv")
        wait(lambda: "replay" in w.s)
        w.select(IDS[24])
        w.send("speed", speed=4)
        w.toggle.click()
        wait(lambda: w.s["replay"]["t"] > 6)
        w.toggle.click()
        wait(lambda: not w.s["replay"]["playing"])
        snap(w, "trace")
        w.open_play(FIX / "trace14.csv")
        wait(lambda: len(w.s["q"]) == 14)
        assert not set(GRIP) & w.s["q"].keys()
        w.open_play(FIX / "dropout14.csv")
        wait(lambda: w.s.get("replay", {}).get("count") == 1264)
        w.alert.click()
        wait(lambda: w.s.get("stale"))
        w.seek(100000)
        wait(lambda: len(w.s.get("stale", [])) == 7)
        snap(w, "dropout")
        f = tmp_path / "out.zip"
        w.rec.send("export", f)
        wait(lambda: f.exists() and zipfile.is_zipfile(f))
        with zipfile.ZipFile(f) as z:
            assert "失能未确认" in z.read("samples.csv").decode()
            assert "失能未确认" in z.read("events.jsonl").decode()
            z.extractall(tmp_path)
        assert Replay(tmp_path / "samples.csv").frames
    finally:
        w.close()
        wait(lambda: not w.proc.state())


@pytest.mark.parametrize("axis", NAMES)
def test_every_axis_executes_alone(axis):
    e = Engine("sim", 0)
    start = e.q.copy()
    goal = {n: 0.0 for n in NAMES}
    goal[axis] = start[axis] + (0.0001 if axis in GRIP else 0.001)
    e.command(dict(op="preview", axes=[axis], steps=[[goal, 0.2, 0]]), 0)
    e.command(dict(op="execute", ticket=e.ticket), 0)
    e.tick(0)
    halfway = e.tick(0.1)
    assert halfway["busy"] and halfway["q"][axis] == pytest.approx((start[axis] + goal[axis]) / 2)
    assert e.tick(0.21)["q"] == {**start, axis: goal[axis]}


def test_book_roundtrip(tmp_path):
    from console.records import save_book

    book = dict(
        format="prime-si-v1", poses={"中文 姿态": simulated_start()}, steps=[["中文 姿态", 1.2, 0.7]]
    )
    p = tmp_path / "空格 测试.json"
    save_book(p, book)
    assert validate_book(json.loads(p.read_text(encoding="utf8"))) == book
    book["steps"][0][2] = float("nan")
    with pytest.raises(ValueError):
        save_book(p, book)
    assert validate_book(json.loads(p.read_text(encoding="utf8")))["steps"][0][2] == 0.7


def test_play_history_after_seek():
    p = Replay(FIX / "trace16.csv")
    p.axis = IDS[24]
    p.seek(8.0)
    values = p.history()
    assert len(values) > 100 and values[0][0] < 0.1 and values[-1][0] <= 8.0
    assert max(row[1] for row in values) > min(row[1] for row in values)
