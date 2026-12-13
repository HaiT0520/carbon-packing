import os
from pathlib import Path
import subprocess
import sys

panel = "--panel16" in sys.argv
if panel and sys.platform == "linux" and os.environ.get("QT_QPA_PLATFORM", "xcb") == "xcb":
    # Serialize launches while the first window is being created. Keep GTK separate from Qt.
    import fcntl
    run = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache")
    run.mkdir(exist_ok=True)
    single = (run / "prime-lite-console.lock").open("a")
    try:
        fcntl.flock(single, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        single.close()
    focus = Path(__file__).with_name("focus_panel.py")
    if subprocess.run([sys.executable, "-I", str(focus)]).returncode == 0 or single.closed:
        sys.exit(0)
if panel:
    sys.argv[0] = "prime-lite-console"

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
from .gui import Window

QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
app = QApplication(sys.argv)
if panel:
    app.setDesktopFileName("prime-lite-console")
w = Window(initial="grip" if panel else "sim")
w.resize(
    min(w.width(), app.primaryScreen().availableGeometry().width() - 10),
    min(w.height(), app.primaryScreen().availableGeometry().height() - 38),
)
w.show()
sys.exit(app.exec_())
