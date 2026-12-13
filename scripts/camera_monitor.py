#!/usr/bin/env python3
"""Local USB camera preview. No robot, ROS, CAN or motor interfaces."""
import argparse
import collections
import datetime
import fcntl
import json
import logging
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from urllib.request import urlopen

# Bound V4L2 wait time when a UVC camera stops producing frames.
os.environ.setdefault("OPENCV_VIDEOIO_V4L_SELECT_TIMEOUT", "3")
import cv2

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/camera-monitor"
STOP = threading.Event()
HAND_OPEN = threading.Lock()


def identity(path):
    # A video node can be recreated with the very same /dev/video number.
    try:
        st = os.stat(path)
        return (st.st_rdev, st.st_ino)
    except OSError:
        return None


def failure(path, opened_as, reading):
    if not opened_as or identity(path) != opened_as:
        return "USB 已断开，等待重新识别"
    if not os.access(path, os.R_OK | os.W_OK):
        return "无摄像头访问权限"
    if reading:
        return "视频读取中断，正在重连"
    try:
        result = subprocess.run(["fuser", os.path.realpath(path)],
                                capture_output=True, timeout=.5, text=True)
        if any(pid.isdigit() and int(pid) != os.getpid() for pid in result.stdout.split()):
            return "另有进程打开摄像头，正在重试"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "摄像头未就绪，正在重连"


def configure(cap, config):
    # Avoid repeated VIDIOC_REQBUFS and UVC format negotiation on each reconnect.
    fmt = cv2.VideoWriter_fourcc(*config["format"])
    if int(cap.get(cv2.CAP_PROP_FOURCC)) != fmt:
        cap.set(cv2.CAP_PROP_FOURCC, fmt)
    if (cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) != (
            config["width"], config["height"]):
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config["width"])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config["height"])
    if cap.get(cv2.CAP_PROP_FPS) != config["fps"]:
        cap.set(cv2.CAP_PROP_FPS, config["fps"])
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)



class Camera:
    def __init__(self, config):
        self.config = config
        self.condition = threading.Condition()
        self.jpeg = None
        self.last = 0
        self.frames = 0
        self.times = collections.deque(maxlen=60)
        self.error = "正在连接"
        self.brightness = None
        self.size = None
        self.reconnects = 0
        self.recoveries = 0
        self.thread = threading.Thread(target=self.capture, daemon=True)

    def offline(self, message):
        with self.condition:
            if self.error != message:
                logging.warning("%s: %s", self.config["id"], message)
            self.error = message
            self.jpeg = None
            self.times.clear()
            self.condition.notify_all()

    def capture(self):
        c = self.config
        path = c["device"]
        lock = HAND_OPEN if c["id"].startswith("hand_") else threading.Lock()
        delay = .25
        while not STOP.is_set():
            node = identity(path)
            if not node:
                self.offline("USB 已断开，等待重新识别")
                STOP.wait(.15)
                delay = .25
                continue
            # Wait for udev to finish replacing the node. Leave the other streams alone.
            if STOP.wait(.2) or identity(path) != node:
                continue
            cap = None
            try:
                with lock:
                    if STOP.is_set() or identity(path) != node:
                        continue
                    cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
                    if not cap.isOpened():
                        raise RuntimeError(failure(path, node, False))
                    configure(cap, c)
                misses = 0
                while not STOP.is_set():
                    ok, frame = cap.read()
                    if identity(path) != node:
                        raise RuntimeError("USB 已断开，等待重新识别")
                    if not ok or frame is None:
                        misses += 1
                        if misses < 3 and self.last and time.monotonic()-self.last < .5:
                            STOP.wait(.03)
                            continue
                        raise RuntimeError(failure(path, node, True))
                    misses = 0
                    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    if not ok:
                        raise RuntimeError("图像编码失败")
                    brightness = float(cv2.cvtColor(frame[::8, ::8], cv2.COLOR_BGR2GRAY).mean())
                    with self.condition:
                        if self.error:
                            if self.frames:
                                self.recoveries += 1
                            logging.info("%s online via %s, recoveries=%d",
                                         c["id"], os.path.realpath(path), self.recoveries)
                        self.jpeg = encoded.tobytes()
                        self.last = time.monotonic()
                        self.times.append(self.last)
                        self.frames += 1
                        self.error = ""
                        self.brightness = round(brightness, 1)
                        self.size = [frame.shape[1], frame.shape[0]]
                        self.condition.notify_all()
                    delay = .25
            except Exception as exc:
                self.offline(str(exc) if isinstance(exc, RuntimeError) else failure(path, node, True))
                with self.condition:
                    self.reconnects += 1
            finally:
                if cap is not None:
                    cap.release()
            if identity(path) == node:
                STOP.wait(delay)
                delay = min(3, delay * 2)
            else:
                delay = .25

    def status(self):
        with self.condition:
            age = time.monotonic() - self.last if self.last else None
            online = age is not None and age < 2 and not self.error
            fps = ((len(self.times)-1)/(self.times[-1]-self.times[0])
                   if online and len(self.times)>1 else 0)
            return dict(**self.config, online=online, frames=self.frames,
                        actual_fps=round(fps, 1), age_ms=round(age*1000) if age is not None else None,
                        brightness=self.brightness, dark=online and self.brightness < 8,
                        size=self.size, error=self.error or ("" if online else "画面超时，等待设备恢复"),
                        reconnects=self.reconnects, recoveries=self.recoveries, resolved_device=os.path.realpath(self.config["device"]))


def serve(args):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    owner = (OUTPUT / "capture.lock").open("a")
    try:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("摄像头监控服务已运行，请复用现有服务")
    cv2.setNumThreads(1)
    configs = json.loads((ROOT / "config/cameras.json").read_text())
    cameras = {c["id"]: Camera(c) for c in configs}
    started = time.monotonic()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def send_bytes(self, data, content_type, code=200, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            try:
                self.route()
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass

        def route(self):
            url = urlparse(self.path)
            if url.path == "/":
                return self.send_bytes((ROOT / "scripts/camera_monitor.html").read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/status":
                payload = dict(service="prime-lite-camera-monitor", timestamp=datetime.datetime.now().astimezone().isoformat(),
                               uptime_s=round(time.monotonic()-started), cameras=[c.status() for c in cameras.values()])
                return self.send_bytes(json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            parts = url.path.strip("/").split("/")
            if len(parts) != 2 or parts[1] not in cameras:
                return self.send_bytes(b"Not found", "text/plain", 404)
            camera = cameras[parts[1]]
            if parts[0] == "snapshot":
                with camera.condition:
                    jpeg = camera.jpeg if camera.last and time.monotonic()-camera.last < 2 and not camera.error else None
                if jpeg is None:
                    return self.send_bytes("暂无实时画面".encode(), "text/plain; charset=utf-8", 503)
                extra = {}
                if "download" in parse_qs(url.query):
                    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                    extra["Content-Disposition"] = f'attachment; filename="{parts[1]}-{stamp}.jpg"'
                return self.send_bytes(jpeg, "image/jpeg", extra=extra)
            if parts[0] == "stream":
                self.connection.settimeout(5)
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                seq = -1
                while not STOP.is_set():
                    with camera.condition:
                        camera.condition.wait_for(lambda: camera.frames != seq or STOP.is_set(), timeout=1)
                        if STOP.is_set():
                            break
                        if (camera.frames == seq or not camera.jpeg
                                or time.monotonic() - camera.last >= 2):
                            # An offline stream must not leak a handler on every client timeout.
                            if select.select([self.connection], [], [], 0)[0]:
                                break
                            # A disconnected camera must not spin or send an old frame.
                            seq = camera.frames
                            continue
                        seq, jpeg = camera.frames, camera.jpeg
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " +
                                     str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                    self.wfile.flush()
                self.close_connection = True
                return
            self.send_bytes(b"Not found", "text/plain", 404)

    # Bind before opening devices, so a duplicate launch cannot contend for cameras.
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.timeout = .5
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: STOP.set())
    for camera in cameras.values():
        camera.thread.start()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "monitor.pid").write_text(str(os.getpid()))
    logging.info("Preview http://127.0.0.1:%s", args.port)
    try:
        while not STOP.is_set():
            server.handle_request()
    finally:
        STOP.set()
        for camera in cameras.values():
            with camera.condition:
                camera.condition.notify_all()
        for camera in cameras.values():
            camera.thread.join(timeout=2)
        server.server_close()
        (OUTPUT / "monitor.pid").unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["serve", "start", "stop", "status"], nargs="?", default="serve")
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.action == "serve":
        serve(args)
        return
    OUTPUT.mkdir(parents=True, exist_ok=True)
    url = f"http://127.0.0.1:{args.port}"
    if args.action == "stop":
        pidfile = OUTPUT / "monitor.pid"
        if not pidfile.exists():
            print("监控服务未运行")
            return
        pid = int(pidfile.read_text())
        cmdline = Path(f"/proc/{pid}/cmdline")
        if cmdline.exists() and str(Path(__file__).resolve()).encode() in cmdline.read_bytes().split(b"\0"):
            os.kill(pid, signal.SIGTERM)
            for _ in range(60):
                if not pidfile.exists() or pidfile.read_text().strip() != str(pid):
                    print("监控已停止，摄像头已释放")
                    return
                time.sleep(.2)
            raise SystemExit("停止尚未完成，请检查日志")
        pidfile.unlink(missing_ok=True)
        print("已清理过期进程记录")
        return
    try:
        with urlopen(url + "/api/status", timeout=2) as response:
            status = json.load(response)
        if status.get("service") != "prime-lite-camera-monitor":
            raise SystemExit("端口已被其他服务使用")
        print(json.dumps(status, ensure_ascii=False, indent=2) if args.action == "status" else url)
        return
    except OSError:
        if args.action == "status":
            raise SystemExit("监控服务未运行")
    with (OUTPUT / "monitor.log").open("ab") as log:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "serve", "--port", str(args.port)],
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    for _ in range(50):
        if process.poll() is not None:
            raise SystemExit(f"启动失败，请检查 {OUTPUT / 'monitor.log'}")
        try:
            with urlopen(url + "/api/status", timeout=.5) as response:
                if json.load(response).get("service") == "prime-lite-camera-monitor":
                    print(url)
                    return
        except OSError:
            time.sleep(.1)
    raise SystemExit(f"启动超时，请检查 {OUTPUT / 'monitor.log'}")


if __name__ == "__main__":
    main()
