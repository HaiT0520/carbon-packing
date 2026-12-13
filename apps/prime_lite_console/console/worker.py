"""Local subprocess. Bounded state outbox ensures a stalled GUI cannot block control."""

import json
import os
import queue
import sys
import threading
import time
from .motion import Engine
from .records import Replay


def main(mode, path=None):
    if mode not in ("sim", "play", "read"):
        raise ValueError("未知模式")
    commands = queue.SimpleQueue()
    states = queue.Queue(2)
    errors = []

    def read():
        try:
            data = b""
            while chunk := os.read(sys.stdin.fileno(), 65536):
                data += chunk
                while b"\n" in data:
                    line, data = data.split(b"\n", 1)
                    commands.put((json.loads(line), time.monotonic()))
        finally:
            commands.put((dict(op="quit", why="界面断开"), time.monotonic()))

    def write():
        while True:
            packet = states.get()
            if packet is None:
                return
            try:
                sys.stdout.buffer.write((json.dumps(packet, allow_nan=False) + "\n").encode())
                sys.stdout.buffer.flush()
            except Exception:
                commands.put((dict(op="quit", why="界面失联"), time.monotonic()))
                return

    threading.Thread(target=read, daemon=True).start()
    writer = threading.Thread(target=write, daemon=True)
    writer.start()
    bridge = play = None
    if mode in ("read",):
        from .ros import connect

        bridge = connect(mode)
    elif mode == "play":
        play = Replay(path)
    e = Engine(mode, time.monotonic(), bridge, play)
    update = 0.0
    try:
        while True:
            batch = []
            for _ in range(256):
                try:
                    batch.append(commands.get_nowait())
                except queue.Empty:
                    break
            critical = [item for item in batch if item[0]["op"] in ("quit", "stop", "release")]
            if critical:
                batch = [
                    next(
                        (x for x in critical if x[0]["op"] == "quit"),
                        next((x for x in critical if x[0]["op"] == "stop"), critical[-1]),
                    )
                ]
            for cmd, stamp in batch:
                try:
                    e.command(cmd, stamp if cmd["op"] == "beat" else time.monotonic())
                except Exception as ex:
                    errors.append(str(ex))
            now = time.monotonic()
            try:
                s = e.tick(now)
            except Exception as ex:
                e.cancel("执行异常 " + str(ex), now)
                errors.append(str(ex))
                if not bridge:
                    raise
                s = dict(mode=mode, q={}, goal={}, state="锁定", reason=e.reason)
                if e.closing:
                    e.done = True
            if now >= update or e.done or critical:
                try:
                    if play:
                        s.update(history=play.history(), axis=play.axis)
                    states.put_nowait(dict(s, errors=errors[-3:], final=e.done))
                    errors = []
                    update = now + 0.049
                except queue.Full:
                    pass
            if e.done:
                break
            time.sleep(0.005 if bridge else 0.01)
    finally:
        if bridge:
            bridge.close()
        try:
            states.put(None, timeout=0.3)
        except queue.Full:
            pass
        writer.join(0.4)


if __name__ == "__main__":
    main(*sys.argv[1:])
