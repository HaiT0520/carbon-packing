import os
import tempfile
import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
temp = tempfile.TemporaryDirectory()
os.environ["PRIME_HOME"] = temp.name


@pytest.fixture(scope="session")
def app():
    from PyQt5.QtWidgets import QApplication

    a = QApplication.instance() or QApplication([])
    a.setQuitOnLastWindowClosed(False)
    return a


@pytest.fixture(autouse=True)
def offline_cameras(monkeypatch):
    from console.cameras import Feed
    monkeypatch.setattr(Feed, "start", lambda self: None)
