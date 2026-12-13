#!/usr/bin/python3
"""Dedicated X11 viewer for the calibrated Prime Lite HDMI display."""
import re, signal, subprocess, sys
import gi
gi.require_version('Gtk','3.0')
gi.require_version('WebKit2','4.1')
gi.require_version("Gdk","3.0")
from gi.repository import Gtk, GLib, WebKit2, Gdk

BASE = 'http://127.0.0.1:18765'
CHECK = '--check' in sys.argv
def monitor():
    text = subprocess.check_output(['xrandr','--query'], text=True)
    for block in re.split(r'\n(?=\S)',text):
        m = re.match(r'(HDMI[-\w]*) connected (800|1600)x\2\+(\d+)\+(\d+) ',block)
        if m and re.search(r'^\s+800x800\s+[^\n]*\*',block,re.M):
            return tuple(map(int,m.groups()[1:]))
    return None

area = monitor()
if not area:
    sys.exit('未检测到使用 800×800 模式的 HDMI 扩展屏')
if '--probe' in sys.argv:
    print('HDMI',area)
    sys.exit()
window = Gtk.Window(type=Gtk.WindowType.POPUP)
window.set_title('Carbon Face 800')
window.set_accept_focus(False)
window.set_decorated(False)
window.set_keep_above(True)
window.set_resizable(False)
window.set_default_size(800,800)
window.move(area[1],area[2])
Gtk.Settings.get_default().set_property("gtk-xft-dpi", 96 * 1024)
view = WebKit2.WebView()
view.set_size_request(800,800)
view.set_is_muted(True)
view.get_settings().set_enable_fullscreen(False)
view.connect('context-menu',lambda *_: True)
def touch(w,event):
    if event.type==Gdk.EventType.TOUCH_BEGIN and not CHECK:
        w.evaluate_javascript("window.panelTap?.('touch')",-1,None,None,None,None,None)
    return False
view.add_events(Gdk.EventMask.TOUCH_MASK)
view.connect("touch-event",touch)
window.add(view)
def refresh(*_):
    global area
    new = monitor()
    if not new:
        print('HDMI disconnected or mode changed. Closing panel.')
        Gtk.main_quit()
    elif new != area:
        area = new
        window.move(area[1],area[2])
    return False
window.get_screen().connect('monitors-changed',lambda *_: GLib.timeout_add(450,refresh))
window.connect('destroy',lambda *_: Gtk.main_quit())
def loaded(w,event):
    if event == WebKit2.LoadEvent.FINISHED:
        print('Loaded',w.get_uri(), 'size', w.get_allocated_width(),w.get_allocated_height(), 'scale', w.get_scale_factor())
def quit_app(*_):
    Gtk.main_quit()
    return False
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT,signal.SIGTERM,quit_app)
view.connect('load-changed',loaded)
view.connect('web-process-terminated',lambda *_: quit_app())
window.show_all()
view.load_uri(BASE+('/display-check.html' if CHECK else '/face?panel=1'))
Gtk.main()
