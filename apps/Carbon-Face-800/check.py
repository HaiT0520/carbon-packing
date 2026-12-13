"""Test the extracted package in isolation. Never connects to a running order."""
from pathlib import Path
from hashlib import sha256
from urllib import request
import sys
import json
import subprocess
import threading

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "face"))


def check():
    count = 0
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, rel = line.split("  ", 1)
        file = (ROOT / rel).resolve()
        if not file.is_relative_to(ROOT) or sha256(file.read_bytes()).hexdigest() != digest:
            raise SystemExit("文件校验失败 " + rel)
        count += 1
    print(f"文件校验通过，共 {count} 个文件", flush=True)
    subprocess.run([sys.executable, "-B", "test_display.py", "-v"], cwd=ROOT / "face", check=True)
    from server import make_server, FILES
    from face_client import FaceClient
    agent = request.build_opener(request.ProxyHandler({}))
    with make_server(0) as app:
        thread = threading.Thread(target=app.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{app.server_port}"
            def read(path):
                with agent.open(base + path, timeout=5) as response:
                    return response.read()
            for route, path in FILES.items():
                if read(route) != path.read_bytes():
                    raise SystemExit("页面或资源异常 " + route)
            client = FaceClient("local-self-test", base + "/api/events")
            client.emit("task_started", items_total=1)
            client.emit("step_started", stage="装箱", speech="测试中文显示", step_remaining_s=10)
            client.close(wait=True)
            live = json.loads(read("/api/state"))["live"]
            if client.errors or live["face"] != "think" or live["speech"] != "测试中文显示":
                raise SystemExit("状态联调失败")
            print(f"本机临时端口通过 {len(FILES)} 个页面与资源校验，事件推送和状态读取正常")
        finally:
            app.shutdown()
            thread.join()


if __name__=="__main__":
    check()
