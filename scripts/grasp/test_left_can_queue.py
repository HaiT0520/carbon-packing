from copy import deepcopy
import pytest
from left_can_queue import validate

def state():
    profile = {k:dict(port='slot'+k,serial=k) for k in ('can0','can1','can2')}
    links = {k:dict(parentdev='slot'+k+':1.0',flags=[],operstate='DOWN',txqlen=10,
                    linkinfo=dict(info_data=dict(state='STOPPED'))) for k in profile}
    queues = {k:dict(kind='pfifo_fast',qlen=0,backlog=0) for k in ('can1','can2')}
    return links,profile,{k:k for k in profile},queues,0

def test_supported():
    args=state()
    validate(*args)
    args[0]['can2']['txqlen']=32
    validate(*args)

@pytest.mark.parametrize('case',['identity','port','state','flags','queue','length','registered'])
def test_refuse(case):
    a=list(state())
    if case=='identity':a[2]['can2']='other'
    if case=='port':a[0]['can2']['parentdev']='usb:1.0'
    if case=='state':a[0]['can1']['operstate']='UP'
    if case=='flags':a[0]['can0']['flags']=['UP']
    if case=='queue':a[3]['can2']['qlen']=1
    if case=='length':a[0]['can2']['txqlen']=128
    if case=='registered':a[4]=1
    before=deepcopy(a)
    with pytest.raises(ValueError):validate(*a)
    assert before==a
