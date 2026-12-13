"""Compile reproducible timelines by exercising the same Order used by /api/events."""
import json
from pathlib import Path
from server import Order, EVENTS

BOOK = dict(id='book',name='画册',category='图书',size_mm=[210,140,12])
CUP = dict(id='cup',name='杯子',category='餐具',size_mm=[80,80,95])
BLOCK = dict(id='block',name='积木',category='玩具',size_mm=[50,50,50])
CASES = {}


class Run:
    def __init__(self,key,title):
        self.order=Order()
        self.t=0
        self.n=0
        self.task=key
        self.rows=[]
        CASES[key]={'title':title,'rows':self.rows}

    def step(self,name,seconds,event='',expected='think',rule='',outcome='接收',**fields):
        self.n+=1
        msg=dict(task_id=self.task,seq=self.n,event=event)
        msg.update(fields)
        result='计时'
        if event:
            try:
                result='接收' if self.order.accept(msg,self.t) else '忽略'
            except ValueError as exc:
                result='拒绝'
                rule=str(exc)
        s=self.order.state(self.t+0.0001)
        assert s['face']==expected,(name,s,expected)
        assert not event or result==outcome,(name,result,outcome)
        s['elapsed']=round(s['elapsed'],2)
        if s['eta'] is not None:
            s['eta']=round(s['eta'],2)
        self.rows.append(dict(title=name,duration=seconds,msg=msg if event else None,
            result=result,rule=rule,state=s,expected=expected,
            items=self.order.meta.get('items_done',len(self.order.items)),
            total=self.order.meta.get('items_total'),done=len(self.order.stages),
            stages=self.order.meta.get('stages_total'),unstable=self.order.unstable))
        self.t+=seconds

    def start(self):
        self.step('接收订单',1.6,'task_started',items_total=3,items_done=0,stages_total=4,stages_done=0)

    def stage(self,key,stage,duration=4):
        self.step(stage,duration,'stage_started',stage_id=key,stage=stage,step_remaining_s=duration)

    def success(self,key,name,done,**data):
        self.step(name,1.25,'stage_completed','joy','仅大阶段完成，闭眼笑 1.25 秒。',stage_id=key,stages_done=done,**data)

    def place(self,item,speech,seconds):
        self.step('放入'+item['name'],seconds,'step_started',item=item,speech=speech,step_remaining_s=seconds)
        self.step(item['name']+'已放好',1.7,'item_placed',item=item,rule='确认放好才计件，不触发阶段庆祝。')

    def finish(self,items):
        self.step('整单欢呼',2.5,'task_completed','cheer','收到整单成功才欢呼。',items=items)
        self.step('物品清单',10.5,expected='summary',rule='按实际分页数轮播一轮，再停留 3 秒。')
        self.step('回到日常',3,expected='summary',rule='前端完成清单后隐藏气泡，回到日常。')
        self.rows[-1]['expected']='idle'


def packing(key,title,fix=''):
    r=Run(key,title)
    r.step('日常待机',3,expected='idle')
    r.start()
    r.stage('box','选箱')
    r.success('box','选箱完成',1)
    r.stage('plan','装箱规划')
    r.success('plan','规划完成',2)
    r.stage('load','装箱',2)
    r.step('铺底垫',3,'step_started',speech='先铺一层底垫～',step_remaining_s=3)
    r.place(BOOK,'先放好画册～',7)
    r.step('加隔片',3,'step_started',speech='加一片隔板～',step_remaining_s=3)
    r.place(CUP,'让我把杯子放稳～',8)
    r.place(BLOCK,'轮到小积木啦～',7)
    r.success('load','装箱阶段完成',3)
    r.stage('test','稳固测试')
    if fix:
        r.step('发现松动',.9,'check_failed','surprise','先惊讶，再露出担心的表情。',hint='侧边有点松')
        r.step('等待调整',1.6,expected='worry')
        if fix=='retry':
            r.step('请求协助',3,'help','worry',speech='请帮我扶一下箱子',hint='等待协助')
            r.step('确认恢复',1,'resumed')
            r.step('补填泡棉',4,'adjusting',action='补填侧边泡棉',step_remaining_s=4)
        else:
            r.step('取出杯子',3,'item_removed',item=CUP,rule='已装数量应从 3 回退到 2。')
            r.step('重新规划',3,'adjusting',speech='换个位置试试～',action='调整布局')
            r.place(CUP,'再放回杯子～',6)
        r.stage('recheck','复测')
    r.success('recheck' if fix else 'test','复测通过' if fix else '测试通过',4,test_passed=True)
    r.finish([BOOK,CUP,BLOCK])


def build():
    CASES.clear()
    packing('normal','正常装箱')
    packing('retry','补填与复测','retry')
    packing('repack','取出重排与复测','repack')
    r=Run('pause','暂停与恢复')
    r.start()
    r.stage('load','装箱',2)
    r.step('等候操作',3,'paused','worry',hint='暂时停止装箱')
    r.step('暂停中收到放入',2,'item_placed','worry','暂停时不能偷偷加一件。','忽略',item=CUP)
    r.step('暂停中收到完成',2,'task_completed','worry',outcome='拒绝')
    r.step('继续装箱',2,'resumed')
    r.place(CUP,'杯子要轻拿轻放～',5)
    r.step('取消订单',4,'cancelled','worry','取消后不播放庆祝。')
    r.step('取消后迟到的成功',2,'task_completed','worry',outcome='忽略')
    r=Run('failure','测试失败与求助')
    r.start()
    r.stage('test','稳固测试')
    r.step('没有通过',.9,'check_failed','surprise')
    r.step('未复测就报成功',2,'task_completed','worry',outcome='拒绝')
    r.step('请求帮忙',3,'help','worry',hint='请检查箱内物品')
    r.step('无法继续',4,'failed','worry',hint='调整未通过')
    r.step('失败后收到成功',2,'task_completed','worry',outcome='忽略')
    r=Run('fast','连续事件与未知总数')
    r.step('接收未定数量的订单',2,'task_started')
    r.stage('fast-box','选箱',2)
    r.step('选箱成功',.45,'stage_completed','joy',stage_id='fast-box')
    r.step('紧接着开始规划',.8,'stage_started','joy','上一步的笑眼播完后，显示最新动作。',stage_id='fast-plan',stage='装箱规划')
    r.step('紧接着进入思考',2)
    r.step('最后阶段成功',.35,'stage_completed','joy',stage_id='fast-plan')
    r.step('立即收到整单成功',.9,'task_completed','joy','先完成短反馈，再无缝接欢呼。')
    r.step('欢呼',2.5,expected='cheer')
    r.step('无清单数据',5,expected='summary')
    r.step('回到日常',3,expected='summary')
    r.rows[-1]['expected']='idle'
    r=Run('sync','倒计时与通信中断')
    r.start()
    r.step('未知尺寸和用时',3,'step_started',item={'name':'小袋子'},speech='看看怎么放～')
    r.step('上游更新时间',3,'progress',step_remaining_s=3)
    r.step('时间到却未确认',2,rule='时间归零不代表成功，仍然思考。')
    r.step('心跳保活',2,'heartbeat')
    r.t+=29
    r.step('超过 30 秒未同步',3,expected='worry',rule='跳过 29 秒等待，显示同步提示。')
    r.step('恢复数据',3,'progress',action='已重新连接',step_remaining_s=3)
    r=Run('dupes','重复、乱序与换单')
    r.start()
    r.step('放好画册',2,'item_placed',item=BOOK)
    r.step('同一件重复确认',2,'item_placed',item=BOOK,rule='物品 ID 相同，仍为一件。')
    r.step('乱序进度',2,'progress',seq=1,outcome='忽略')
    r.success('a','大阶段成功',1)
    r.step('重复阶段成功',2,'stage_completed',stage_id='a',outcome='忽略')
    r.step('上单结束',1,'task_completed','cheer',items=[BOOK],items_total=1)
    r.task='new-order'
    r.start()
    r.rows[-1].update(title='新单打断欢呼',rule='重置件数，取消旧单动画。')
    r.step('旧单迟到',2,'task_completed',task_id='dupes',outcome='忽略')
    r=Run('long','同名物品与长清单')
    r.step('接收大订单',2,'task_started',items_total=5,items_done=0)
    r.step('核对清单',2,'progress',items_done=5)
    r.finish([CUP,{**CUP,'id':'cup2'},dict(name='蓝色陶瓷手绘纪念马克杯礼盒套装',category='易碎餐具',size_mm=[213,147,120]),BOOK,BLOCK])
    seen={a['msg']['event'] for c in CASES.values() for a in c['rows'] if a['msg']}
    assert seen==EVENTS
    return CASES

if __name__=='__main__':
    data=build()
    print(len(data),sum(len(x['rows']) for x in data.values()),len(EVENTS))
    Path(__file__).with_name('traces.js').write_text('// Generated by scenarios.py from server.Order\nconst traces='+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
