const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const cv=$('#screen'), ov=$('#overlay'), ns=ov.namespaceURI, space=$('#space');
const clone=structuredClone, unique=()=>crypto.randomUUID();
let obj=projectDefaults(), sel=['eye1'], poseId='idle',tab='prop',tool='select',sec=0,zoom=1,ox=0,oy=0,node=-1;
let mirrored=true,playing=false,started=0,drag=null,auto=false,historyBack=[],historyNext=[],previous=null;
let control={mode:'live',branch:'normal',index:0}, live=null, animTime=0, lastSent=0, ready=false;
const pic=()=>cv.contentWindow.studio, doc=()=>cv.contentDocument;
const layer=()=>obj.layers.find(l=>l.id===sel[0]), pose=()=>obj.expressions.find(p=>p.id===poseId);
const note=msg=>$('#status').textContent=msg;
const act=(id,fn)=>$(id).onclick=fn;
function el(tag,text,parent,cls){
  const a=document.createElement(tag);if(text!=null)a.textContent=text;
  if(cls)a.className=cls;parent?.append(a);return a;
}
function btn(parent,text,fn,on=false){
  const a=el('button',text,parent,on?'active':'');a.onclick=fn;return a;
}
function option(parent,value,text){const a=el('option',text,parent);a.value=value;return a;}
function remember(){
  historyBack.push(clone(obj));if(historyBack.length>55)historyBack.shift();historyNext=[];
}
function restore(a,b){
  if(!a.length)return;
  b.push(obj);obj=a.pop();repair();draw();saveDraft();
}
function repair(){
  sel=sel.filter(id=>obj.layers.some(l=>l.id===id));if(!layer())sel=['eye1'];if(!pose())poseId='idle';node=-1;
}
let timer, replaceId=null;
function saveDraft(){
  clearTimeout(timer);timer=setTimeout(async()=>{
    try{await storeDraft(obj);note('草稿已保存')}catch{note('自动保存失败，请导出')}
    if(auto)publish(false);
  },280);
}
function storeDraft(data){
  return new Promise((resolve,reject)=>{
    const req=indexedDB.open('carbon-face',1);
    req.onupgradeneeded=()=>req.result.createObjectStore('project');
    req.onerror=reject;
    req.onsuccess=()=>{
      const db=req.result;
      const st=db.transaction('project',data?'readwrite':'readonly').objectStore('project');
      const op=data?st.put(data,'draft'):st.get('draft');
      op.onsuccess=()=>{resolve(op.result);db.close()};op.onerror=reject;
    };
  });
}
async function post(key,data){
  const r=await fetch('/api/'+key,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  if(!r.ok)throw Error('HTTP '+r.status);return r.json();
}
async function publish(manual=true){
  try{
    if(manual){const remote=await(await fetch('/api/state')).json();previous=remote.project||projectDefaults();}
    await post('project',obj);note('已应用到外屏');
  }catch{note('上屏失败，请检查服务')}
}
function commit(){draw();saveDraft()}
function change(fn){remember();fn();repair();commit()}
function fit(){
  const side=Math.floor(Math.min(space.clientWidth,space.clientHeight)-20);
  $('#artboard').style.cssText=`width:${side}px;height:${side}px;transform:translate(-50%,-50%) translate(${ox}px,${oy}px) scale(${zoom})`;
  $('#zoom').textContent=Math.round(100*zoom)+'%';
  requestAnimationFrame(mark);
}
new ResizeObserver(fit).observe(space);
function render(full=true){
  if(!ready)return;
  pic().preview(full?obj:null,poseId,sec,true);
  $('#scrub').value=sec;$('#clock').textContent=sec.toFixed(2)+' s';
  mark();
}
function draw(){
  $('#name').value=obj.name;
  $('#themes').replaceChildren();
  ['银白','茶棕','樱粉','深蓝'].forEach((v,i)=>{
    const b=btn($('#themes'),v,()=>change(()=>{obj.theme=i;obj.charm=i}),obj.theme===i);
    const dot=el('b');dot.style.background=['#529cf2','#d28a5d','#f999c3','#17bba8'][i];b.prepend(dot);
  });
  $('#haired').classList.toggle('active',obj.hair);
  $('#bare').classList.toggle('active',!obj.hair);
  $('#accessory').selectedIndex=obj.charm<0?4:obj.charm;
  $('#layers').replaceChildren();
  for(const l of [...obj.layers].reverse()){
    const row=el('div',null,$('#layers'),'layer'+(sel.includes(l.id)?' active':''));
    el('span',(l.parent?'↳ ':'')+l.name,row);
    row.onclick=e=>select(l.id,e.shiftKey);
    btn(row,l.hidden?'隐':'显',e=>{e.stopPropagation();change(()=>l.hidden=!l.hidden)});
    btn(row,l.locked?'解锁':'锁',e=>{e.stopPropagation();change(()=>l.locked=!l.locked)});
  }
  $('#expr').replaceChildren();
  obj.expressions.forEach(p=>option($('#expr'),p.id,p.name));
  $('#expr').value=poseId;
  $('#scrub').max=pose().duration;
  sec=Math.min(sec,pose().duration);
  $('#ticks').replaceChildren();
  for(const key of pose().keys[sel[0]]||[]){
    const b=btn($('#ticks'),'◆',()=>seek(key.t));
    b.style.left=100*key.t/pose().duration+'%';b.title=key.t+' 秒，拖动改时间';
    b.onpointerdown=e=>{remember();drag={type:'key',key};b.setPointerCapture(e.pointerId)};
    b.onpointermove=e=>{
      if(drag?.key!==key)return;
      const r=$('#scrub').getBoundingClientRect();
      key.t=sec=+(pose().duration*Math.min(1,Math.max(0,(e.clientX-r.left)/r.width))).toFixed(2);
      pose().keys[sel[0]].sort((a,b)=>a.t-b.t);
      b.style.left=100*sec/pose().duration+'%';render();
    };
    b.onpointerup=()=>{drag=null;commit()};
  }
  panel();render();
}
function select(id,add=false){
  if(!add)sel=[id];else if(sel.includes(id)){if(sel.length>1)sel=sel.filter(k=>k!==id)}
  else sel.unshift(id);node=-1;tab='prop';draw();
}
function seek(t){playing=false;$('#play').textContent='播放';sec=+t;render(false);panel()}
function target(l){
  const keys=pose().keys[l.id];
  if(!keys?.length)return l;
  let key=keys.find(k=>Math.abs(k.t-sec)<.005);
  if(!key){key=addKey(l)}
  return key;
}
function addKey(l){
  const a=sample(l,pose(),sec),k={t:sec};
  for(const name in neutral)k[name]=a[name];
  let keys=pose().keys[l.id]||=[];
  pose().keys[l.id]=[...keys.filter(x=>Math.abs(x.t-sec)>.005),k].sort((x,y)=>x.t-y.t);
  return k;
}
function setProp(l,key,value){
  target(l)[key]=value;
  if(mirrored&&['eye1','eye-1','brow1','brow-1'].includes(l.id)){
    const twin=obj.layers.find(m=>m.id===l.id.replace(/-?1$/,l.id.includes('-')?'1':'-1'));
    if(twin&&!twin.locked)target(twin)[key]=['x','angle'].includes(key)?-value:value;
  }
}
const box=$('#panel');
const heading=t=>el('h3',t,box), row=()=>el('div',null,box,'row'), help=t=>el('p',t,box);
function input(name,value,type,fn,options={}){
  const wrap=el('label',name,box),a=el(type==='select'?'select':'input',null,wrap);
  a.setAttribute('aria-label',name);
  if(type==='select')for(const [k,v] of Object.entries(options))option(a,k,v);
  else a.type=type;
  if(type==='checkbox')a.checked=value;else a.value=value;
  a.onchange=()=>change(()=>fn(type==='checkbox'?a.checked:a.value));
  return a;
}
function range(name,o,k,min,max,step=1,fn=null){
  const wrap=el('label',name,box),a=el('input',null,wrap),b=el('input',null,wrap);
  let dirty=false;
  for(const x of [a,b]){
    x.type=x===a?'range':'number';Object.assign(x,{min,max,step,value:o[k]});
    x.setAttribute('aria-label',name+(x===b?'数值':''));
    x.oninput=()=>{
      if(!dirty){remember();dirty=true}
      const v=Math.min(max,Math.max(min,Number(x.value)));if(x===a)b.value=v;else a.value=v;
      if(fn)fn(v);else o[k]=v;render();
    };
    x.onchange=commit;
  }
}
function panel(){
  box.replaceChildren();
  all('[data-tab]').forEach(b=>b.classList.toggle('active',tab===b.dataset.tab));
  const l=layer(),p=pose(),v=sample(l,p,sec);
  if(tab==='control')return controls();
  if(tab==='prop'){
    heading('图层 · '+l.name);
    input('名称',l.name,'text',s=>l.name=s);
    if(l.locked){help('图层已锁定。点击左侧的解锁按钮后继续。');return}
    if(!parts[l.id])input('显示范围',l.only||'','select',v=>l.only=v,{'':'全部表情',...Object.fromEntries(obj.expressions.map(p=>[p.id,p.name]))});
    input('双眼联动',mirrored,'checkbox',x=>mirrored=x);
    for(const [name,k,a,b,step] of [['水平','x',-900,900],['垂直','y',-900,900],['缩放','scale',.05,4,.01],['旋转','angle',-180,180],['不透明','alpha',0,1,.01]])
      range(name,v,k,a,b,step,x=>setProp(l,k,x));
    const line=row();
    btn(line,'水平居中',()=>change(()=>setProp(l,'x',500-l.cx)));
    btn(line,'重置变换',()=>change(()=>Object.assign(target(l),neutral)));
    if(!l.points&&!l.group)btn(box,'用素材替换此层',()=>{replaceId=l.id;$('#files').click()});
    if(parts[l.id]&&l.src)btn(box,'恢复原始部件',()=>change(()=>{delete l.src;delete l.w;delete l.h}));
    if(l.points){
      heading('路径与节点');
      input('描边',l.stroke,'color',c=>l.stroke=c);
      range('线宽',l,'width',0,48);
      input('闭合路径',l.closed,'checkbox',c=>l.closed=c);
      input('渐变填充',l.filled,'checkbox',c=>l.filled=c);
      for(const k of ['fill','end'])input(k==='fill'?'起点色':'终点色',l[k],'color',c=>l[k]=c);
      btn(box,'复制图层',()=>change(()=>{const copy=clone(l);copy.id=unique();copy.name+=' 副本';copy.x+=24;obj.layers.push(copy);sel=[copy.id]}));
      const r=row();
      btn(r,'删除节点',()=>{if(node>=0)change(()=>l.points.splice(node,1))});
      btn(r,'平滑 / 尖角',()=>{if(node>=0)change(()=>{
        const a=l.points[node];if(a.u!=null){delete a.u;delete a.v;delete a.i;delete a.j}
        else Object.assign(a,{u:a.x+50,v:a.y,i:a.x-50,j:a.y});
      })});
      help('节点工具可拖动锚点、手柄。双击线段附近可插入节点。');
    }
    heading('眼睛与眉毛');
    range('瞳孔大小',obj,'pupil',.8,1.18,.01);
    range('视线 X',obj,'irisX',-34,34);range('视线 Y',obj,'irisY',-22,22);
    range('瞳色偏移',obj,'hue',-180,180);
    const c=obj.colors[obj.theme]||={};
    input('眉色',c.brow||['#8493cc','#a76759','#d276a1','#43f7df'][obj.theme],'color',x=>c.brow=x);
    range('边缘留量',obj,'margin',0,8);
    help('选择部件，拖动位置。添加首个关键帧后，修改位置等属性会在当前时间自动记帧。');
  }
  if(tab==='motion'){
    heading('表情与关键帧');
    input('名称',p.name,'text',x=>p.name=x);
    input('基础表情',p.base,'select',x=>p.base=x,poses);
    range('时长 / 秒',p,'duration',.5,20,.1,x=>{for(const keys of Object.values(p.keys))for(const key of keys)key.t*=x/p.duration;p.duration=x});
    input('平滑缓动',p.ease,'checkbox',x=>p.ease=x);
    input('循环播放',p.loop,'checkbox',x=>p.loop=x);
    heading('业务触发');
    const ev={...poses,task_started:'任务开始',stage_started:'阶段开始',stage_completed:'阶段成功',check_failed:'测试未通过',help:'需要协助',paused:'暂停',failed:'失败',adjusting:'调整中'};
    const trigger=el('select',null,box);
    for(const [k,v] of Object.entries(ev))option(trigger,k,v);
    trigger.value=p.base;
    const text=el('input',null,box);text.placeholder='限定阶段名称（可空）';text.style.width='100%';
    btn(box,'绑定到当前表情',()=>change(()=>obj.bindings[trigger.value+(text.value?':'+text.value:'')]=p.id));
    for(const [k,v] of Object.entries(obj.bindings))if(v===p.id)btn(box,k+'  × 解除',()=>change(()=>delete obj.bindings[k]));
    heading('嘴形与眼睛');
    for(const [name,k,a,b,step] of [['嘴宽','mouthWidth',.65,1.4,.05],['张口幅度','mouthOpen',.6,1.5,.05],['笑眼大小','joySize',.65,1.4,.05],['眨眼时长','lidDuration',.18,.56,.01]]){
      const target=k==='lidDuration'?obj:(p.tuning??={});
      range(name,{[k]:target[k]??obj[k]??(k==='lidDuration'?.31:1)},k,a,b,step,x=>target[k]=x);
    }
    btn(box,'恢复此表情的默认嘴形与笑眼',()=>change(()=>delete p.tuning));
    heading('日常动作');
    for(const [name,k,a,b,step] of [['呼吸周期','period',2,10,.1],['起伏幅度','breath',0,8],['眨眼间隔','blink',2,12],['单眼间隔','wink',5,100],['视线幅度','gaze',0,1.5,.05],['动作速度','speed',.4,2,.05]])range(name,obj,k,a,b,step);
  }
  if(tab==='layout'){
    heading('当前表情的气泡');
    input('台词',p.speech,'text',v=>p.speech=v).placeholder='沿用业务台词';
    input('轮播内容',p.rows||'','text',v=>p.rows=v).placeholder='多页用 | 分隔';
    help('留空跟随事件。自定义内容会覆盖对应业务文案，剩余时间由上游提供。');
    input('靠左显示',obj.left,'checkbox',v=>obj.left=v);
    range('最小宽度',obj,'bw',320,600);
    range('水平内距',obj,'padding',20,46);
    range('侧边距 %',obj,'bx',1,32);range('上边距 %',obj,'by',1,70);
    range('台词字号',obj,'font',30,52);range('小字字号',obj,'small',21,33);
    range('轮播秒数',obj,'page',1,6,.1);
  }
}
function controls(){
  heading('外屏播放');
  const state=el('p','正在同步',box);state.id='liveStatus';
  const modes=row();
  for(const [key,label] of Object.entries({live:'真实',manual:'手动',demo:'自动'}))
    btn(modes,label,()=>drive({mode:key,index:0,offset:0,paused:false}),control.mode===key);
  if(control.mode!=='live'){
    input('排练脚本',control.branch||'normal','select',x=>drive({branch:x,index:0,offset:0}),branchNames);
    const run=stepsFor(control.branch,obj);
    if(control.mode==='manual'){
      input('当前画面',control.index||0,'select',x=>drive({index:+x}),Object.fromEntries(run.map((s,i)=>[i,(i+1)+' '+(s[2]||'日常')])));
      const r=row();
      for(const [x,n] of [[-1,'上一步'],[1,'下一步']])btn(r,n,()=>drive({index:((control.index||0)+x+run.length)%run.length,offset:0}));
    }
    const r=row();
    btn(r,control.paused?'继续':'暂停',()=>drive({paused:!control.paused,offset:animTime}));
    btn(r,'重新播放',()=>drive({index:0,offset:0,paused:false}));
  }
  heading('同步选项');
  input('修改后自动上屏',auto,'checkbox',x=>auto=x);
  help('中央是草稿。右侧按钮直接切换外屏的运行模式。真实模式接收本机 POST /api/events。排练不会控制机器人。');
  btn(box,'查看外屏当前画面',()=>window.open('/face','_blank'));
  btn(box,'流程与表情预览',()=>$('#review').click());
}
async function drive(o){
  try{control={...control,...o};await post('control',control);panel()}catch{note('无法更新模式')}
}
async function poll(){
  try{
    const data=await(await fetch('/api/state?rev='+lastSent)).json();
    lastSent=data.revision;control=data.control;live=data.live;
    animTime=(control.offset||0)+(control.paused?0:data.age);
    const s=$('#liveStatus');
    if(s)s.textContent='外屏 · '+({demo:'自动演示',manual:'手动排练',live:'真实流程'}[control.mode])+'　订单 '+(live.task_id||'—')+'　'+(live.speech||'待机');
  }catch{note('服务离线')}
  setTimeout(poll,650);
}
function setTool(t){
  tool=t;node=-1;all('[data-tool]').forEach(b=>b.classList.toggle('active',b.dataset.tool===tool));
  ov.style.cursor=t==='select'?'move':t==='pan'?'grab':'crosshair';
  mark();
}
function pointer(e){const r=ov.getBoundingClientRect();return {x:(e.clientX-r.left)/r.width*1000,y:(e.clientY-r.top)/r.height*1000}}
function local(pt,id,reverse=false){
  const g=doc().querySelector('[data-layer="'+CSS.escape(id)+'"]');
  const a=g.getCTM(),s=1000/cv.clientWidth;
  const m=new DOMMatrix([a.a*s,a.b*s,a.c*s,a.d*s,a.e*s,a.f*s]);
  return new DOMPoint(pt.x,pt.y).matrixTransform(reverse?m:m.inverse());
}
function mark(){
  if(!ready)return;ov.replaceChildren();
  function make(tag,attrs){
    const n=document.createElementNS(ns,tag);
    for(const k in attrs)n.setAttribute(k,attrs[k]);ov.append(n);return n;
  }
  const l=layer();
  if(!l||playing)return;
  if(l.points&&['node','pen'].includes(tool)){
    for(const [k,pt] of l.points.entries()){
      const a=local(pt,l.id,true);
      if(node===k)for(const [u,v] of [['u','v'],['i','j']])if(pt[u]!=null){
        const c=local({x:pt[u],y:pt[v]},l.id,true);
        make('line',{x1:a.x,y1:a.y,x2:c.x,y2:c.y,stroke:'#3758bc','stroke-width':2/zoom});
        make('circle',{cx:c.x,cy:c.y,r:7/zoom,fill:'#ff8743','data-h':u,'data-idx':k});
      }
      make('circle',{cx:a.x,cy:a.y,r:7/zoom,fill:node===k?'#1359ed':'white',stroke:'#145bc2','stroke-width':2/zoom,'data-idx':k});
    }
  }else if(tool==='select'){
    for(const id of sel){
      const a=sample(obj.layers.find(x=>x.id===id),pose(),sec);
      const c=local({x:a.cx,y:a.cy},id,true);
      const [w,h]=id.includes('eye')?[321,255]:id==='hair'?[995,995]:id==='cheeks'?[735,143]:id.includes('brow')?[175,76]:id==='nose'?[45,45]:id==='mouth'?[175,114]:[a.w||192,a.h||194];
      make('rect',{x:c.x-w*a.scale/2,y:c.y-h*a.scale/2,width:w*a.scale,height:h*a.scale,rx:10,fill:'none',stroke:'#2772ed','stroke-width':2/zoom,'stroke-dasharray':'8 5',transform:`rotate(${a.angle} ${c.x} ${c.y})`});
    }
  }
}
function hit(p){
  const x=p.x*cv.clientWidth/1000,y=p.y*cv.clientHeight/1000;
  const nodes=doc().elementsFromPoint(x,y);
  if(nodes.some(n=>n.closest('#bubble')))return 'bubble';
  for(const n of nodes){
    const group=n.closest('[data-layer]');if(!group)continue;
    if(group.getAttribute('opacity')==='0'||n.closest('[opacity="0"]'))continue;
    return group.dataset.layer;
  }
}
function newLayer(extra){
  const l={...neutral,id:unique(),name:'新图层',cx:500,cy:500,...extra};
  obj.layers.push(l);sel=[l.id];node=-1;return l;
}
function bounds(l){
  const xs=l.points.map(a=>a.x),ys=l.points.map(a=>a.y);
  if(xs.length){l.cx=(Math.max(...xs)+Math.min(...xs))/2;l.cy=(Math.max(...ys)+Math.min(...ys))/2;
    l.w=Math.max(25,Math.max(...xs)-Math.min(...xs));l.h=Math.max(25,Math.max(...ys)-Math.min(...ys));}
}
ov.onpointerdown=e=>{
  if(playing)seek(sec);
  const p=pointer(e);ov.setPointerCapture(e.pointerId);
  if(tool==='pan'||e.button===1){drag={type:'pan',x:e.clientX-ox,y:e.clientY-oy};return}
  if(tool==='select'){
    const id=hit(p);
    if(!id)return;
    if(id==='bubble'){remember();tab='layout';panel();drag={type:'bubble',p,x:obj.bx,y:obj.by};return}
    if(e.shiftKey||!sel.includes(id))select(id,e.shiftKey);
    remember();
    drag={type:'move',p,parts:sel.map(id=>obj.layers.find(l=>l.id===id)).filter(l=>!l.locked).map(l=>[l,clone(target(l))])};
    return;
  }
  if(tool==='node'){
    if(!layer().points||layer().locked)return;
    if(!e.target.dataset.idx)return;
    remember();node=+e.target.dataset.idx;
    drag={type:'node',handle:e.target.dataset.h};mark();return;
  }
  remember();
  if(tool==='free'||!layer().draft){
    newLayer({points:[],draft:true,stroke:'#613554',width:6,fill:'#ffc2cc',end:'#ef749e',name:tool==='free'?'笔画':'曲线'});
  }
  if(layer().locked)return;
  layer().points.push(p);node=layer().points.length-1;drag={type:tool,p};tab='prop';render();
};
ov.onpointermove=e=>{
  if(!drag||drag.type==='key')return;
  const p=pointer(e),l=layer(),k=drag.type;
  if(k==='pan'){ox=e.clientX-drag.x;oy=e.clientY-drag.y;fit();return}
  if(k==='move'){
    for(const [a,v] of drag.parts){
      setProp(a,'x',Math.round(v.x+p.x-drag.p.x));setProp(a,'y',Math.round(v.y+p.y-drag.p.y));
    }
  }else if(k==='bubble'){
    obj.bx=Math.max(1,Math.min(32,Math.round(drag.x+(obj.left?1:-1)*(p.x-drag.p.x)/10)));
    obj.by=Math.max(1,Math.min(70,Math.round(drag.y+(p.y-drag.p.y)/10)));
  }else if(k==='free'){
    const a=l.points.at(-1);if(Math.hypot(p.x-a.x,p.y-a.y)<5)return;l.points.push(p);
  }else if(k==='pen'){
    const a=l.points[node];Object.assign(a,{u:p.x,v:p.y,i:2*a.x-p.x,j:2*a.y-p.y});
  }else if(k==='node'){
    const r=local(p,l.id),a=l.points[node];
    if(drag.handle){a[drag.handle]=r.x;a[drag.handle==='i'?'j':'v']=r.y}
    else{
      for(const [u,v] of [['u','v'],['i','j']])if(a[u]!=null){a[u]+=r.x-a.x;a[v]+=r.y-a.y}
      a.x=r.x;a.y=r.y;
    }
  }
  render();
};
ov.onpointerup=ov.onpointercancel=()=>{
  if(!drag)return;
  const k=drag.type;drag=null;
  if(k==='free'||k==='pen'){bounds(layer());if(k==='free')layer().draft=false;}
  if(k!=='pan')commit();
};
ov.ondblclick=e=>{
  const l=layer();
  if(tool==='pen'&&l.points){l.draft=false;setTool('node');commit()}
  else if(tool==='node'&&l.points&&!l.locked){
    const r=local(pointer(e),l.id),pt={x:r.x,y:r.y};
    let index=0,d=Infinity;
    l.points.forEach((a,i)=>{const b=l.points[(i+1)%l.points.length];
      const dist=Math.hypot(a.x-r.x,a.y-r.y)+Math.hypot(b.x-r.x,b.y-r.y);
      if(dist<d){index=i+1;d=dist}});
    change(()=>l.points.splice(index,0,pt));
  }
};
space.onwheel=e=>{e.preventDefault();zoom=Math.min(4,Math.max(.45,zoom*(e.deltaY<0?1.12:.89)));fit()};
function reorder(dir){change(()=>{const i=obj.layers.indexOf(layer()),j=Math.max(0,Math.min(obj.layers.length-1,i+dir));obj.layers.splice(j,0,...obj.layers.splice(i,1))})}
act('#lower',()=>reorder(-1));act('#raise',()=>reorder(1));
act('#group',()=>{if(sel.length<2)return note('按 Shift 选中多个图层');change(()=>{
  const ids=[...sel];const parent=newLayer({name:'组合',group:true});obj.layers.filter(l=>ids.includes(l.id)).forEach(l=>l.parent=parent.id);
})});
act('#ungroup',()=>change(()=>{const id=layer().id;obj.layers.forEach(l=>{if(l.parent===id)delete l.parent});delete layer().parent;if(layer().group)obj.layers=obj.layers.filter(l=>l.id!==id)}));
act('#remove',()=>change(()=>{for(const l of obj.layers)if(sel.includes(l.id)&&!l.locked){
  if(parts[l.id])l.hidden=true;else obj.layers=obj.layers.filter(m=>m!==l);
}}));
act('#fit',()=>{zoom=1;ox=oy=0;fit()});
act('#undo',()=>restore(historyBack,historyNext));act('#redo',()=>restore(historyNext,historyBack));
act('#haired',()=>change(()=>obj.hair=true));act('#bare',()=>change(()=>obj.hair=false));
$('#accessory').onchange=e=>change(()=>obj.charm=e.target.selectedIndex===4?-1:e.target.selectedIndex);
$('#name').onchange=e=>change(()=>obj.name=e.target.value);
all('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;panel()});
all('[data-tool]').forEach(b=>b.onclick=()=>{if(layer().draft)layer().draft=false;setTool(b.dataset.tool)});
act('#copyPose',()=>change(()=>{
  const copy=clone(pose());copy.name+=' 副本';copy.id=unique();obj.expressions.push(copy);poseId=copy.id;tab='motion';
}));
act('#key',()=>change(()=>{for(const id of sel)addKey(obj.layers.find(l=>l.id===id))}));
act('#dropKey',()=>change(()=>{pose().keys[sel[0]]=(pose().keys[sel[0]]||[]).filter(k=>Math.abs(k.t-sec)>.01)}));
$('#expr').onchange=e=>{poseId=e.target.value;seek(0);draw()};
$('#scrub').oninput=e=>seek(e.target.value);
function tick(now){
  if(!playing)return;
  sec=(now-started)/1000;
  if(sec>=pose().duration){
    if(!pose().loop)return seek(pose().duration);
    started=now;sec=0;
  }
  render(false);requestAnimationFrame(tick);
}
act('#play',()=>{if(playing)return seek(sec);playing=true;started=performance.now()-sec*1000;$('#play').textContent='暂停';requestAnimationFrame(tick)});
document.onkeydown=e=>{
  if(['INPUT','SELECT'].includes(e.target.tagName))return;
  if(e.ctrlKey&&e.key==='z'){e.preventDefault();$('#undo').click()}
  if(e.ctrlKey&&e.key==='y')$('#redo').click();
  if(e.key==='Escape'){if(layer().draft)layer().draft=false;setTool('select')}
};
act('#send',()=>publish());
act('#prior',async()=>{if(!previous)return note('暂无先前版本');await post('project',previous);note('已回滚外屏')});
act('#reset',()=>change(()=>obj=projectDefaults()));
act('#save',()=>{
  const a=document.createElement('a');a.download=obj.name+'.json';
  a.href=URL.createObjectURL(new Blob([JSON.stringify(obj)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
});
act('#open',()=>$('#load').click());act('#asset',()=>{replaceId=null;$('#files').click()});
$('#load').onchange=async e=>{
  try{
    const data=JSON.parse(await e.target.files[0].text());
    if(data.version!==1||!Array.isArray(data.layers)||!Array.isArray(data.expressions)||!data.expressions.length||
      !Object.keys(parts).every(id=>data.layers.some(l=>l.id===id)))throw Error();
    change(()=>{obj=data;poseId='idle';sel=['eye1']});
  }catch{note('无法读取项目，请检查文件')}e.target.value='';
};
$('#files').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  try{
    if(file.size>5*1024*1024)throw Error('单个素材限 5 MB');
    if(file.name.toLowerCase().endsWith('.svg')){
      const xml=new DOMParser().parseFromString(await file.text(),'image/svg+xml');
      if(xml.documentElement.localName!=='svg'||xml.querySelector('parsererror,script,foreignObject,image,style,use,animate,set')||
        [...xml.querySelectorAll('*')].some(n=>[...n.attributes].some(a=>/^on|href/i.test(a.name)||/url\(\s*[^#]|@import/i.test(a.value))))
        throw Error('只支持不含脚本或外链的独立 SVG');
    }
    const url=URL.createObjectURL(file),img=new Image();img.src=url;await img.decode();URL.revokeObjectURL(url);
    const a=document.createElement('canvas'),scale=Math.min(1,1600/Math.max(img.width,img.height));
    a.width=Math.max(1,img.width*scale);a.height=Math.max(1,img.height*scale);
    a.getContext('2d').drawImage(img,0,0,a.width,a.height);
    const k=260/Math.max(a.width,a.height);
    change(()=>{
      const dst=obj.layers.find(l=>l.id===replaceId);
      if(dst){
        const scale=(dst.w||({hair:1000,nose:30,mouth:150,charm:156,cheeks:680}[dst.id]||260))/a.width;
        Object.assign(dst,{src:a.toDataURL(),w:a.width*scale,h:a.height*scale});
      }else newLayer({name:file.name,src:a.toDataURL(),w:a.width*k,h:a.height*k});
    });replaceId=null;setTool('select');
  }catch(err){note(err.message)}e.target.value='';
};
async function init(){
  if(ready)return;
  if(location.protocol==='file:'){note('请先运行 server.py 再访问 /editor');return}
  ready=true;
  try{obj={...obj,...await storeDraft()}}catch{}
  repair();fit();draw();poll();note('仅预览 · 800 × 800');
}
cv.onload=init;
if(location.protocol!=='file:'&&pic())init();
act('#review',()=>{
  if(playing)seek(sec);
  const host=el('div',null,document.body);host.id='reviewHost';
  openReview(host,obj,typeof source==='string'?source:null,(config,id)=>{
    if(config)change(()=>{obj=config;poseId=id||'idle';sec=0;tab='motion'});
  });
});
