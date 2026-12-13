"""Show the already open panel on this Ubuntu X11 desktop. No control messages."""
import gi
gi.require_version("Wnck", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkX11, Wnck

screen = Wnck.Screen.get_default()
if screen:
    screen.force_update()
    for win in screen.get_windows():
        if win.get_class_instance_name() != "prime-lite-console":
            continue
        now = GdkX11.x11_get_server_time(Gdk.get_default_root_window())
        workspace = win.get_workspace()
        if workspace and workspace != screen.get_active_workspace():
            workspace.activate(now)
        if win.is_minimized():
            win.unminimize(now)
        win.activate(now)
        Gdk.Display.get_default().sync()
        raise SystemExit(0)
raise SystemExit(1)
