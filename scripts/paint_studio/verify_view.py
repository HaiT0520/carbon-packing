"""Exercise the supplied face in an invisible WebKit view on a private port."""
import json, sys, threading
from pathlib import Path
from urllib import request,error
import gi
gi.require_version('WebKit2','4.1')
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,GLib,WebKit2
import tempfile
from hub import make
def pump(seconds):
    loop=GLib.MainLoop()
    GLib.timeout_add(round(seconds*1000),lambda: loop.quit())
    loop.run()
def evaluate(js):
    out=[]
    def finish(view,result):
        try: out.append(view.evaluate_javascript_finish(result).to_string())
        except Exception as e: out.append(str(e))
    view.evaluate_javascript(js,-1,None,None,None,finish)
    for _ in range(50):
        pump(.02)
        if out: return out[0]
    raise RuntimeError('No response from WebKit')

with tempfile.TemporaryDirectory() as folder, make(0,Path(folder)) as app:
    base='http://127.0.0.1:'+str(app.server_port)
    print('Isolated test',base,flush=True)
    thread=threading.Thread(target=app.serve_forever,daemon=True)
    thread.start()
    agent=request.build_opener(request.ProxyHandler({}))
    win=Gtk.Window(type=Gtk.WindowType.POPUP)
    win.set_accept_focus(False)
    Gtk.Widget.set_opacity(win,0.0)
    win.move(-900,-900)
    Gtk.Settings.get_default().set_property('gtk-xft-dpi',96*1024)
    view=WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
    view.get_settings().set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
    view.set_size_request(800,800)
    win.add(view)
    win.show_all()
    view.load_uri(base+'/face')
    seq=0
    def event(name,**kw):
        global seq
        seq+=1
        payload=dict(task_id='local-validation',event=name,seq=seq,**kw)
        req=request.Request(base+'/api/events',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        with agent.open(req,timeout=2) as r: assert json.load(r)['accepted']
    def expect(label,delay=.52):
        pump(delay)
        result=evaluate("""JSON.stringify([innerWidth,innerHeight,external.live.face,
        document.querySelector('#bubble').hidden?'idle':document.querySelector('#bubble').dataset.state,
        document.querySelector('#speech').textContent,document.querySelector('#time').textContent])""")
        print(result,flush=True)
        data=json.loads(result)
        assert data[:4]==[800,800,label,label],label
        return data
    try:
        expect('idle',1.4)
        assert evaluate("window.panelTap('touch');'tap'")=='tap'
        pump(.8)
        print('touch',evaluate("JSON.stringify([document.body.dataset.face,q('#rose').getAttribute('opacity'),q('#speech').textContent])"))
        assert evaluate("document.body.dataset.face")=='shy'
        assert evaluate("Number(q('#rose').getAttribute('opacity'))>.8")=='true'
        pump(3.0)
        assert evaluate("document.body.dataset.face")=='idle'
        event('task_started',items_total=1)
        event('stage_started',stage='装箱',stage_id='packing',step_remaining_s=7)
        assert '秒' in expect('think')[5]
        item={'name':'卡片','id':'1','size_mm':[50,80,1]}
        event('item_placed',item=item)
        event('stage_completed',stage_id='packing',stage='装箱')
        expect('joy')
        event('check_failed',stage='稳固测试')
        expect('surprise')
        expect('worry',.75)
        event('adjusting')
        try: event('task_completed')
        except error.HTTPError as e: assert e.code==400
        else: raise AssertionError('unexpected success')
        expect('think')
        event('stage_completed',stage='复测',stage_id='retry',test_passed=True)
        expect('joy')
        event('task_completed',items=[item])
        expect('cheer',1.2)
        expect('summary',2.6)
        pump(5.8)
        assert evaluate("document.querySelector('#bubble').hidden")=='true'
        print('OK - returned to idle')
        view.load_uri(base+'/studio')
        pump(1.3)
        print(evaluate("JSON.stringify([document.title,document.querySelectorAll('.rule').length,document.querySelectorAll('#faces button').length])"))
        assert evaluate("document.querySelectorAll('#faces button').length")=='8'
        evaluate("document.querySelector('[data-page=design]').click();'ok'")
        pump(1.5)
        assert evaluate("document.querySelector('#editor').contentDocument.querySelectorAll('.layer').length>0")=='true'
        print('OK - full editor')
        evaluate("document.querySelector('[data-page=debug]').click();document.querySelector('#test').click();'ok'")
        pump(.5)
        assert evaluate("document.querySelector('#result').textContent.includes('已接收')")=='true'
        print('OK - sandbox')
    finally:
        win.destroy()
        app.shutdown()
        thread.join()
