import bisect
import csv
import json
import os
import queue
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path
from .model import NAMES, ARMS, IDS, MOTORS, number, require, show

DATA = Path(os.getenv("PRIME_HOME", Path.home() / ".local/share/prime-lite-console"))
FIELDS = "time_s,mode,axis,unit,target,measured,error,velocity,effort,temp,bits,motor_mode,confirmation,stop_reason,event,source_time".split(
    ","
)


def val(s):
    return number(float(s))


class Replay:
    """One independent file per instance. Time is entirely local to that file."""

    def __init__(self, path):
        self.frames, self.times, self.alerts = [], [], []
        self.path = Path(path)
        with self.path.open(encoding="utf-8-sig", newline="") as f:
            rows = csv.DictReader(f)
            fields = rows.fieldnames
            require(fields and len(fields) == len(set(fields)), "CSV 表头空或重复")
            if "motor_id" in fields:
                self.kind = "逐轴诊断"
                self.dropout(rows)
            elif "command_gap_mm" in fields:
                self.kind = "单爪中止"
                require(self.path.stem in ("gap18", "gap28"), "请保留 gap18 或 gap28 文件名以区分左右")
                n = IDS[int(self.path.stem[-2:])]
                for r in rows:
                    self.add(
                        val(r["seconds"]),
                        {n: val(r["feedback_gap_mm"]) / 2000},
                        {n: val(r["command_gap_mm"]) / 2000},
                        event=r["phase"] + " · 中止记录，未完成回程",
                    )
                self.alerts.append(len(self.frames) - 1)
            elif "axis" in fields:
                self.kind = "本机记录"
                self.local(rows)
            else:
                cols = {
                    n: ("measured_" + n if "measured_" + n in fields else n)
                    for n in NAMES
                    if n in fields or "measured_" + n in fields
                }
                targets = [n for n in NAMES if "target_" + n in fields]
                require(
                    set(cols) in (set(ARMS), set(NAMES)) and (not targets or set(targets) == set(cols)),
                    "实测或目标列不完整",
                )
                self.kind = f"{len(cols)} 轴" + ("跟踪" if targets else "手动")
                for r in rows:
                    self.add(
                        val(r["time_s"]),
                        {n: val(r[k]) for n, k in cols.items()},
                        {n: val(r["target_" + n]) for n in targets},
                    )
        require(self.frames, "空记录")
        self.i = 0
        self.t = self.times[0]
        self.speed = 1.0
        self.running = False
        self.axis = NAMES[0]

    def add(self, t, q, goal, **extra):
        require(t >= 0 and (not self.times or t >= self.times[-1]), "文件时间倒退")
        prev = self.frames[-1]["q"] if self.frames else {}
        moving = sorted(
            (n for n in q if n in prev and abs(show(n, q[n] - prev[n])) > 0.05),
            key=lambda n: abs(show(n, q[n] - prev[n])),
            reverse=True,
        )
        self.times.append(t)
        self.frames.append(dict(q=q, goal=goal, moving=moving, **extra))

    def dropout(self, rows):
        q, diag = {}, {}
        flagged = False
        for r in rows:
            t, n = val(r["time_s"]), IDS[int(r["motor_id"])]
            q[n] = val(r["pos_rad"])
            diag[n] = dict(
                stamp=t,
                temp=val(r["temp_C"]),
                effort=val(r["torque_Nm"]),
                mode=int(r["mode_state"]),
                bits=int(r["fault_bits"]),
            )
            # Playback marker only, never a hardware timeout.
            stale = [a for a, d in diag.items() if t - d["stamp"] > 0.1]
            bad = bool(stale or any(d["bits"] for d in diag.values()))
            if bad and not flagged:
                self.alerts.append(len(self.frames))
            flagged |= bad
            self.add(
                t,
                q.copy(),
                {},
                diag=diag.copy(),
                stale=stale,
                event="断流 · 失能未确认（历史）" if flagged else "电机反馈 · 无停机请求时间",
                confirm={
                    a: ("失能未确认" if a in stale else "报告模式 " + str(d["mode"]))
                    for a, d in diag.items()
                },
            )

    def local(self, rows):
        import itertools

        last = ""
        for key, group in itertools.groupby(rows, lambda r: r["time_s"]):
            q, goal, diag, confirm = {}, {}, {}, {}
            for r in group:
                n = r["axis"]
                if not n:
                    continue
                require(
                    n in MOTORS and r["unit"] == MOTORS[n]["unit"] and n not in diag, "本机日志轴或单位错误"
                )
                if r["measured"]:
                    q[n] = val(r["measured"])
                if r["target"]:
                    goal[n] = val(r["target"])
                diag[n] = {
                    k: val(r[col])
                    for k, col in [
                        ("velocity", "velocity"),
                        ("effort", "effort"),
                        ("temp", "temp"),
                        ("bits", "bits"),
                        ("mode", "motor_mode"),
                    ]
                    if r[col]
                }
                if r["confirmation"]:
                    confirm[n] = r["confirmation"]
            if r["stop_reason"] and r["stop_reason"] != last:
                self.alerts.append(len(self.frames))
            last = r["stop_reason"]
            self.add(val(key), q, goal, diag=diag, confirm=confirm, event=last or r["event"])

    def seek(self, t):
        self.t = min(max(number(t), self.times[0]), self.times[-1])
        self.i = bisect.bisect_right(self.times, self.t) - 1
        if self.i == len(self.frames) - 1:
            self.running = False

    def next_alert(self):
        require(self.alerts, "文件无故障或中止标记")
        self.seek(self.times[next((i for i in self.alerts if i > self.i), self.alerts[0])])
        self.running = False

    def history(self):
        start = bisect.bisect_left(self.times, self.t - 8)
        stride = max(1, (self.i - start) // 320)
        indices = list(range(start, self.i, stride)) + [self.i]
        n = self.axis
        return [
            [
                self.times[i],
                self.frames[i]["q"].get(n) if n not in self.frames[i].get("stale", []) else None,
                self.frames[i]["goal"].get(n),
            ]
            for i in indices
        ]

    def tick(self, dt):
        if self.running:
            self.seek(self.t + dt * self.speed)
        current = self.frames[self.i]
        if self.kind == "逐轴诊断":
            current = dict(
                current,
                buses=[
                    "历史断流" if any(n in current["stale"] for n in side) else "历史反馈"
                    for side in (ARMS[:7], ARMS[7:])
                ],
            )
        return dict(
            current,
            replay=dict(
                t=self.t,
                end=self.times[-1],
                kind=self.kind,
                playing=self.running,
                speed=self.speed,
                index=self.i,
                count=len(self.frames),
                alerts=len(self.alerts),
            ),
        )


def validate_book(data):
    require(isinstance(data, dict) and data.get("format") == "prime-si-v1", "姿态版本错误")
    poses, steps = data["poses"], data["steps"]
    require(isinstance(poses, dict) and isinstance(steps, list) and len(steps) <= 100, "序列最多 100 帧")
    for label, q in poses.items():
        require(isinstance(label, str) and label.strip() and len(label) <= 48, "姿态名须为 1–48 字")
        require(isinstance(q, dict) and set(q) in (set(ARMS), set(NAMES)), "姿态轴集不完整")
        for v in q.values():
            number(v)
    for label, d, h in steps:
        require(label in poses and 0 < number(d) <= 600 and 0 <= number(h) <= 600, "帧名或时长错误")
    return data


def save_book(path, book):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(validate_book(book), ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


class Recorder(threading.Thread):
    """All disk activity for logs and exports stays off the executor and GUI."""

    def __init__(self, home=DATA):
        super().__init__(daemon=True)
        self.jobs = queue.SimpleQueue()
        self.results = queue.SimpleQueue()
        self.home = home
        self.start()

    def send(self, op, arg=None):
        self.jobs.put((op, arg, time.monotonic()))

    def run(self):
        handles = []
        try:
            self.home.mkdir(parents=True, exist_ok=True)
            while True:
                op, a, t = self.jobs.get()
                if op == "quit":
                    break
                try:
                    if op == "new":
                        for f in handles:
                            f.close()
                        folder = (
                            self.home / "logs" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-" + a)
                        )
                        folder.mkdir(parents=True)
                        handles = [
                            (folder / n).open("w", encoding="utf8", newline="")
                            for n in ("samples.csv", "events.jsonl")
                        ]
                        out = csv.writer(handles[0])
                        out.writerow(FIELDS)
                        base = flush = t
                        last = None
                    elif op == "sample":
                        s = a
                        for n in NAMES:
                            q, g = s["q"].get(n), s["goal"].get(n)
                            d = s.get("diag", {}).get(n, {})
                            out.writerow(
                                [
                                    t - base,
                                    s["mode"],
                                    n,
                                    MOTORS[n]["unit"],
                                    g,
                                    q,
                                    None if g is None or q is None else g - q,
                                    *[d.get(k) for k in ("velocity", "effort", "temp", "bits", "mode")],
                                    s.get("confirm", {}).get(n),
                                    s.get("reason"),
                                    s.get("event"),
                                    s.get("replay", {}).get("t"),
                                ]
                            )
                        event = {
                            k: s.get(k)
                            for k in (
                                "mode",
                                "state",
                                "reason",
                                "event",
                                "confirm",
                                "buses",
                                "ownership",
                                "services",
                                "errors",
                                "details", "results", "phases", "move", "note", "diagnostic", "single",
                            )
                        }
                        if event != last:
                            handles[1].write(
                                json.dumps(dict(event, time_s=t - base), ensure_ascii=False) + "\n"
                            )
                            last = event
                            flush = 0
                        if t - flush >= 1:
                            for f in handles:
                                f.flush()
                            flush = t
                    elif op == "export":
                        for f in handles:
                            f.flush()
                        with zipfile.ZipFile(a, "w", zipfile.ZIP_DEFLATED) as z:
                            for f in handles:
                                z.write(f.name, Path(f.name).name)
                        self.results.put(("ok", "已导出本段日志"))
                    elif op == "save":
                        save_book(*a)
                    elif op in ("load", "import"):
                        book = validate_book(json.loads(Path(a).read_text(encoding="utf-8-sig")))
                        if op == "import":
                            save_book(self.home / "poses.json", book)
                        self.results.put(("book", book))
                except Exception as e:
                    self.results.put(("error", "文件操作失败 " + str(e)))
        except Exception as e:
            self.results.put(("error", "日志不可用 " + str(e)))
        finally:
            for f in handles:
                f.close()
