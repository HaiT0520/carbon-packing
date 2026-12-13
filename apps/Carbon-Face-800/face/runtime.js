let project=projectDefaults(), mounted=[], external=null, revision=-1, lastSync=0, cursor=null;
function mountLayers(){
  const panel=q('#portrait');
  mounted=[];
  const base=new Map(Object.keys(parts).map(k=>[k,document.getElementById(k)]));
  panel.replaceChildren();
  const spare=document.createElementNS('http://www.w3.org/2000/svg','g');
  spare.style.display='none';svg.append(spare);
  for(const part of base.values())spare.append(part);
  const create=tag=>document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const l of project.layers){
    const g=create('g');
    g.dataset.layer=l.id;
    if(base.has(l.id)&&!l.src)g.appendChild(base.get(l.id));
    else if(l.points){
      const path=create('path');
      const gradient=create('linearGradient');
      gradient.id='grad'+mounted.length;
      for(const [k,v] of [l.fill,l.end].entries()){
        const stop=create('stop');attr(stop,'offset',k);attr(stop,'stop-color',/^#[0-9a-f]{6}$/i.test(v)?v:'#ffffff');gradient.append(stop);
      }
      g.append(gradient);
      attr(path,'d',pathD(l));
      attr(path,'stroke',/^#[0-9a-f]{6}$/i.test(l.stroke)?l.stroke:'none');
      attr(path,'stroke-width',l.width);
      attr(path,'fill',l.filled?'url(#'+gradient.id+')':'none');
      attr(path,'stroke-linecap','round');attr(path,'stroke-linejoin','round');
      g.append(path);
    } else if(/^data:image\/(png|jpeg|webp);base64,/.test(l.src)){
      const img=create('image');
      for(const [k,v] of Object.entries({href:l.src,x:l.cx-l.w/2,y:l.cy-l.h/2,width:l.w,height:l.h}))attr(img,k,v);
      g.append(img);
    }
    mounted.push(g);panel.append(g);
  }
}
function setProject(obj){
  if(!obj)return;
  project=structuredClone(obj);
  apply(project);
}
function layersAt(pose,t){
  projected(project.layers,pose,t).forEach(({l,tr,alpha,hidden},i)=>{
    const g=mounted[i];if(!g)return;
    transform(g,tr);setOpacity(g,hidden||l.only&&l.only!==pose?.id?0:alpha);
    g.style.pointerEvents=hidden||l.locked?'none':'auto';
  });
}
function present(scene,elapsed,t,instant,trigger='',stage=''){
  let [state,,speech,rows,eta]=scene;
  let pose=cursor?project.expressions.find(p=>p.id===cursor.id):expressionFor(project,trigger,stage,state);
  let seconds=cursor?.t??elapsed;
  const page=project.page||2.5;
  let info=detailsFor(project,pose,rows);
  if(state==='summary'&&!cursor&&elapsed>=Math.max(5,info.length*page+3)){
    state='idle';speech='';pose=expressionFor(project,'','','idle');info=[];
  }
  if(pose){
    state=pose.base;
    if(pose.speech)speech=pose.speech;
    if(!cursor)seconds=pose.loop?seconds%pose.duration:Math.min(seconds,pose.duration);
  }
  const b=q('#bubble');
  b.hidden=!speech;
  if(speech){
    b.dataset.state=state;
    b.style.right=project.left?'auto':project.bx+'%';
    b.style.left=project.left?project.bx+'%':'auto';
    b.style.minWidth=((project.bw||408)/10)+'vmin';
    b.style.paddingInline=((project.padding||38)/10)+'vmin';
    b.style.top=Math.min(70,project.by)+'%';
    b.style.setProperty('--main',project.font);
    b.style.setProperty('--minor',project.small);
    const say=splitText(speech,Math.floor((state==="cheer"?427:516)/project.font));
    const values={speech:say[Math.floor(elapsed/page)%say.length],detail:info[Math.floor(elapsed/page)%info.length]||'',
      time:eta!=null?(eta>0?'约 '+Math.ceil(eta)+' 秒':'用时更新中'):''};
    for(const [k,v] of Object.entries(values)){
      const node=q('#'+k);
      if(node.textContent!==v){
        node.textContent=v;
        if(k!=='time')node.animate([{opacity:.4,translate:'0 3px'},{opacity:1,translate:'0 0'}],{duration:180});
      }
    }
  }
  frame(t,state,instant,pose?.tuning);
  layersAt(pose,seconds);
  const lids=eyes.filter(e=>+e.open.getAttribute('opacity')<.1).length;
  return {lid:state==='idle'&&lids?(lids===1?'单眼 wink':'眨眼'):'',face:state,pose:pose?.id,speech:b.hidden?'':q('#speech').textContent,detail:b.hidden?'':q('#detail').textContent,time:b.hidden?'':q('#time').textContent};
}
function liveUpdate(t,instant){
  const {control:c,live:l,age}=external;
  const sinceSync=Math.max(0,(performance.now()-lastSync)/1000);
  if(c.mode==='live'){
    if(sinceSync>2.5)return present(['worry',0,'等一下，正在同步…',['与面屏服务断开']],0,t,instant);
    return present([l.face,0,l.speech,l.rows,l.eta==null?null:Math.max(0,l.eta-sinceSync)],l.elapsed+sinceSync,t,instant,l.event,l.stage);
  }
  const run=stepsFor(c.branch,project);
  let dt=(c.offset||0)+(c.paused?0:age+sinceSync);
  let scene=run[c.index||0]||run[0];
  if(c.mode==='demo'){
    dt%=run.reduce((a,s)=>a+s[1],0);
    for(const s of run){if(dt<s[1]){scene=s;break;}dt-=s[1];}
  }
  if(c.mode==='manual')dt=Math.min(dt,scene[1]-.001);
  renderTrace(scene[5].state,dt,t,instant);
}
async function sync(){
  try{
    const data=await (await fetch('/api/state?rev='+revision)).json();
    if(data.project){
      setProject(data.project);
      try{localStorage.setItem('carbon-active',JSON.stringify(data.project))}catch{}
    }
    revision=data.revision;external=data;lastSync=performance.now();mode=data.control.mode;
  }catch{}
  setTimeout(sync,220);
}
function preview(obj,id,sec,hold){
  if(obj)setProject(obj);
  const pose=project.expressions.find(a=>a.id===id);
  if(!pose)return;
  cursor={id,t:sec};
  const scene=scenes.find(s=>s[0]===pose.base);
  if(hold){paused=true;present(scene,sec,1000+sec*1000,true);}
  else{paused=false;cursor=null;switchMode(pose.base);}
}
window.studio={preview,apply:setProject,feed(data){external=data;lastSync=performance.now();mode=data.control.mode}};
if(location.pathname==='/face'){
  window.addEventListener('DOMContentLoaded',()=>{
    try{setProject(JSON.parse(localStorage.getItem('carbon-active')))}catch{}
    sync();
  });
}
function renderTrace(s,dt,t,instant){
  return present([s.face,0,s.speech,s.rows,s.eta==null?null:Math.max(0,s.eta-dt)],s.elapsed+dt,t,instant,s.event,s.stage);
}
if(window.parent!==window){
  addEventListener('message',e=>{
    if(e.source!==window.parent||e.data?.type!=='carbon-replay')return;
    const {config,step,dt,clock,seek,freeze}=e.data;
    if(config)setProject(config);
    if(!step)return;
    paused=true;cursor=null;
    if(step.forceId)cursor={id:step.forceId,t:dt};
    const out=renderTrace(step,dt,clock,seek);
    for(const animation of q('#bubble').getAnimations({subtree:true})){
      if(freeze){
        if(animation instanceof CSSAnimation && animation.animationName!=='arrive')animation.pause();
        else if(Number.isFinite(animation.effect.getComputedTiming().endTime))animation.finish();
      }else if(animation.playState==='paused')animation.play();
    }
    window.parent.postMessage({type:'carbon-report',out},'*');
  });
}
