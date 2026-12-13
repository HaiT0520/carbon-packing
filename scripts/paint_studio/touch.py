"""Map only the known direct touchscreen to the calibrated 800px HDMI window."""
import re,subprocess
def cmd(*a):
    return subprocess.check_output(a,text=True,timeout=2,stderr=subprocess.DEVNULL)
def info():
    dev=cmd('xinput','list','--id-only','HID 413d:2107').strip()
    if not dev.isdigit() or 'Touch mode: direct' not in cmd('xinput','list','--long',dev):raise ValueError()
    props=cmd('xinput','list-props',dev)
    m=re.search(r'Coordinate Transformation Matrix \(\d+\):\s*([^\n]+)',props)
    return dev,tuple(map(float,m[1].split(',')))
def matches(a,b):
    return len(a)==len(b)==9 and max(abs(x-y) for x,y in zip(a,b))<.000002
def matrix():
    display=cmd('xrandr','--current')
    w,h=map(int,re.search(r'current (\d+) x (\d+)',display).groups())
    rect=next((block for block in re.split(r'\n(?=\S)',display)
        if re.match(r'HDMI[\w-]* connected (800|1600)x\1\+',block) and re.search(r'^\s+800x800\s+[^\n]*\*',block,re.M)),None)
    if not rect:raise ValueError()
    x,y=map(int,re.search(r'\+(\d+)\+(\d+)',rect).groups())
    return (799/w,0,(x+.5)/w,0,799/h,(y+.5)/h,0,0,1)
def change(dev,m):
    cmd('xinput','set-prop',dev,'Coordinate Transformation Matrix',*map(str,m))
def monitor(hub,stop):
    import time
    previous=None
    errors=(OSError,subprocess.SubprocessError,ValueError,TypeError,AttributeError)
    def restore():
        nonlocal previous
        if previous:
            try:
                dev,old,new=previous
                current,actual=info()
                if dev==current and matches(new,actual):change(dev,old)
            except errors:pass
            previous=None
    while not stop.is_set():
        if time.monotonic()-hub.panel<4:
            try:
                dev,actual=info()
                target=matrix()
                if previous and previous[0]!=dev:previous=None
                if not matches(actual,target):
                    old=previous[1] if previous else actual
                    change(dev,target)
                    previous=(dev,old,target)
                    if not matches(info()[1],target):raise ValueError()
                    hub.log('touch','触摸映射','HID 413d:2107 → HDMI 800 × 800')
                hub.touch_status='已映射'
            except errors:hub.touch_status='未检测到触屏'
        else:
            restore()
            hub.touch_status='等待面屏'
        stop.wait(2)
    restore()
