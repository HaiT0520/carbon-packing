// Inline in the studio, or standalone in preview.html.
function openReview(host,draft,sourceHTML,finish){
  const config=structuredClone(draft);
  const custom=config.expressions;
  const root=host.attachShadow({mode:'open'});
  root.innerHTML=`<style>
  *{box-sizing:border-box} :host{font:14px/1.5 "Microsoft YaHei","Noto Sans CJK SC",sans-serif;color:#182f4a;background:#edf2f8;display:block;position:fixed;inset:0;z-index:1000;overflow:auto}
  header,footer,nav,.row,.legend{display:flex;align-items:center;gap:8px}
  header{padding:12px 20px;background:#fff;border-bottom:1px solid #dbe4ef}
  h1{font-size:18px;margin:0 12px 0 0} h2{font-size:15px;margin:14px 0 8px}
  .spacer{flex:1}main{display:grid;grid-template-columns:256px minmax(390px,1fr) 302px;min-height:610px;height:calc(100vh - 61px);min-width:1010px}
  aside{overflow:auto;scrollbar-width:thin;background:#fff;padding:14px}
  button,input,select{font:inherit;color:inherit;min-width:0;accent-color:#2362ce}
  button,select{background:#fff;border:1px solid #d7dfed;border-radius:9px;padding:7px 10px;cursor:pointer}
  button:hover,.on{background:#edf4ff;border-color:#86adeb;color:#1552af}
  button:disabled{opacity:.4;cursor:default}button.primary{background:#215ccb;color:white;border-color:#215ccb}
  select.full,.wide{width:100%} .list button{text-align:left;display:flex;width:100%;align-items:center;gap:8px;margin:3px 0;padding:8px;border-color:transparent}
  .list button.on{border-color:#a6c9ff}.list button span{flex:1} small,p,.sub{font-size:12px;color:#61758d}small{font-variant-numeric:tabular-nums}
  .list strong{display:block;font-size:12px;padding:14px 6px 3px;color:#607894}
  section{display:grid;grid-template-rows:50px minmax(0,1fr) auto;min-height:0;overflow:hidden}
  .legend,footer,nav{justify-content:center} .stage{min-height:0;display:grid;place-items:center}
  iframe{border:0;border-radius:12px;box-shadow:0 0 0 7px #14283d,0 10px 28px #1a284734;background:white}
  footer{padding:14px 8px 10px}nav{padding:6px 0 16px;gap:6px}
  #clock{width:68%;max-width:610px}.data{padding:12px 14px;border-radius:14px;background:#eff5ff}
  #stepTitle{font-weight:700;font-size:18px;margin:2px 0 8px}.badge{color:#1d6a59;background:#dcf5e9;border-radius:6px;font-size:12px;padding:3px 7px}
  .warn{color:#a24814;background:#fff1da}.row{justify-content:space-between;margin:6px 0}
  .row select{max-width:164px}.label{color:#617990}#speech{font-size:16px;font-weight:bold;margin:10px 0 2px}
  #extra{min-height:23px;overflow-wrap:anywhere}.mods label{display:flex;justify-content:space-between;margin:7px 0;align-items:center}.mods input{width:120px}
  pre{font:12px/1.55 Consolas,monospace;overflow-wrap:anywhere;white-space:pre-wrap;background:#f2f5f9;padding:9px;border-radius:8px}
  details{margin-top:12px}summary{cursor:pointer}#rule{margin:7px 0 0;color:#55708b}.cap{font-size:12px;color:#55708b}
  @media(max-height:760px){aside{padding:10px}.row{margin:4px 0}h2{margin-top:10px}}
  </style>
  <header><h1>面屏试映台</h1><button id="flow">按流程</button><button id="types">按表情</button><div class="spacer"></div><small>800 × 800　·　离线回放</small><button id="back">返回</button><button class="primary" id="accept">保留调整并编辑</button></header>
  <main><aside><select aria-label="场景" id="branch" class="full"></select><div class="list"></div></aside>
  <section><div class="legend"><strong id="route"></strong><small id="count"></small></div>
  <div class="stage"><iframe title="实际面屏渲染" allowfullscreen></iframe></div>
  <div><footer><input id="clock" aria-label="时间定位" type="range" value="0" step=".01" min="0"><small id="elapsed"></small></footer>
  <nav><button id="prev">上一步</button><button id="play" class="primary">播放</button><button id="next">下一步</button><button id="again">重播</button>
  <select id="rate" aria-label="速度"><option value=".25">0.25×</option><option value=".5">0.5×</option><option selected value="1">1×</option><option value="2">2×</option><option value="4">4×</option></select>
  <label><input type="checkbox" id="repeat">单步循环</label></nav></div></section>
  <aside><div class="data"><div class="row"><small id="event"></small><span class="badge" id="result"></span></div>
  <div id="stepTitle"></div><div id="counters"></div><small id="expected"></small><div class="row"><span>实际表情</span><b id="actual"></b></div>
  <div id="speech"></div><div id="extra"></div><div id="rule"></div></div>
  <details id="log"><summary>查看事件和判定依据</summary><pre></pre></details>
  <h2>选择表现</h2><div class="row">表情<select id="pick"></select></div><p id="scope"></p>
  <div class="row">配色<select id="color"></select></div><div class="row">构图<select id="style"></select></div><div class="row">配件<select id="deco"></select></div>
  <label><input type="checkbox" id="single" checked> 只调整当前表情的嘴形和笑眼</label>
  <div class="mods"></div><button id="reset" class="wide">恢复进入时的设置</button><p id="tip"></p></aside></main>`;
  const $=s=>root.querySelector(s),frame=$('iframe'),dropdown=$('#branch');
  const set=(id,text)=>{const el=$(id);if(el.textContent!==text)el.textContent=text};
  const options=(el,labels,val)=>{el.replaceChildren();for(const [k,v] of Object.entries(labels))el.add(new Option(v,k));el.value=val};
  const labels=['银白湖蓝','茶棕琥珀','樱粉星瞳','深蓝薄荷'];
  const mods=[['嘴宽','mouthWidth',.65,1.4,.05,1],['张口幅度','mouthOpen',.6,1.5,.05,1],['笑眼大小','joySize',.65,1.4,.05,1],['眨眼秒数','lidDuration',.18,.56,.01,.31],['边缘留量','margin',0,8,1,0]];
  const groups={daily:'日常小动作',work:'工作与完成',alert:'异常与求助',library:'全部表情与自定义'};
  const examples={
    daily:[['平常呼吸','idle',4,0],['双眼眨眼','idle',1.1,1.84],['视线移动','idle',2.7,3.1],['单眼 wink','idle',1.65,9.48],['闭眼停帧','blink',2,0]],
    work:[['思考与倒计时','think',8,0],['阶段成功 ><','joy',1.25,0],['整单欢呼','cheer',2.5,0],['轮播清单','summary',10.5,0]],
    alert:[['惊讶张口','surprise',1.5,0],['委屈求助','worry',3,0]],
    library:custom.map(p=>[p.name,p.base,Math.max(2,p.duration),0,p.id])
  };
  function example([title,face,duration,offset,id]){
    const sample=Object.values(traces).flatMap(c=>c.rows).find(x=>x.expected===face&&x.state.face===face&&(face!=='think'||x.title==='放入杯子'));
    const state={...sample?.state,face,elapsed:0,event:'',stage:'',clockOffset:offset,forceId:id};
    if(face==='idle'||face==='wink'||face==='blink')Object.assign(state,{speech:'',rows:[]});
    return [face,duration,title,state.rows,state.eta,{title,state,expected:face,result:'单项',rule:'独立试看，不会改变真实订单。'}];
  }
  let flow=true,id='normal',run=[],index=0,position=0,duration=0,starts=[],playing=true,last=performance.now(),loaded=false,dirty=true,jump=true,raf,actual=null,lastPost=0;
  function choices(){
    options($('#color'),labels,config.theme);options($('#style'),['仅五官','完整脸型'],+config.hair);
    options($('#deco'),['爱心纸箱','胶带卷','快递标签','缓冲泡泡','无配件'],config.charm<0?4:config.charm);
    $('.mods').replaceChildren();
    const st=run[index]?.[5]?.state;
    const current=st&&(config.expressions.find(p=>p.id===st.forceId)||expressionFor(config,st.event,st.stage,st.face));
    for(const [name,k,min,max,step,init] of mods){
      const w=document.createElement('label'),a=document.createElement('input'),v=document.createElement('small');
      const perPose=current&&$('#single').checked&&['mouthWidth','mouthOpen','joySize'].includes(k);
      Object.assign(a,{type:'range',min,max,step,value:(perPose?current?.tuning?.[k]:null)??config[k]??init});
      a.setAttribute('aria-label',name);v.textContent=a.value;
      a.oninput=()=>{if(perPose)(current.tuning??={})[k]=+a.value;else config[k]=+a.value;v.textContent=a.value;dirty=true};
      w.append(name,a,v);$('.mods').append(w);
    }
  }
  function syncPick(){
    choices();
    const s=run[index][5].state,k=bindKey(s.event,s.stage,s.face)+(s.stage?':'+s.stage:'');
    const found=expressionFor(config,s.event,s.stage,s.face);
    options($('#pick'),{'':'沿用默认',...Object.fromEntries(custom.map(p=>[p.id,p.name]))},config.bindings[k]||'');
    $('#pick').disabled=!flow||run[index][0]==='idle'&&s.face==='summary';
    $('#scope').textContent=$('#pick').disabled?'可在工作室继续调此表情。':'关联范围　'+k+'　·　'+(found?.name||'默认');
    $('#pick').onchange=e=>{if(e.target.value)config.bindings[k]=e.target.value;else delete config.bindings[k];dirty=jump=true;syncPick()};
  }
  function detail(){
    const row=run[index][5],s=row.state;
    $('.list').querySelectorAll('button').forEach((el,i)=>{el.classList.toggle('on',i===index);if(i===index)el.scrollIntoView({block:'nearest'})});
    set('#event',row.msg?.event||(!flow?'表情试映':'计时切换'));
    set('#stepTitle',row.title);set('#result',row.result);
    $('#result').className='badge'+(['忽略','拒绝'].includes(row.result)?' warn':'');
    set('#counters',flow?`已装 ${row.items}/${row.total??'—'} 件　阶段 ${row.done}/${row.stages??'—'}${row.unstable?' · 待复测':''}`:'');
    set('#rule',row.rule||'按事件更新气泡和进度。');
    const caption=run[index][0];
    set('#expected','预期 · '+(poses[caption]||'闭眼'));
    set('pre',JSON.stringify({输入:row.msg||'无新事件',状态:s,期望:row.expected,持续秒数:run[index][1]},null,2));
    set('#count',`${index+1} / ${run.length}　·　${run[index][1]} 秒`);
    syncPick();
  }
  function rebuild(key){
    id=key;position=0;index=0;jump=true;last=performance.now();
    $('#flow').classList.toggle('on',flow);$('#types').classList.toggle('on',!flow);
    options(dropdown,flow?branchNames:groups,id);
    run=flow?stepsFor(id,config):examples[id].map(example);
    duration=0;starts=run.map(x=>{const t=duration;duration+=x[1];return t});
    $('#clock').max=duration;$('.list').replaceChildren();
    set('#route',dropdown.selectedOptions[0].textContent);
    let group='';
    run.forEach((x,i)=>{
      const entry=x[5],s=entry.state;
      const g=flow?(s.event==='task_completed'?'完成与清单':s.stage||'待机与接单'):groups[id];
      if(g!==group){group=g;const h=document.createElement('strong');h.textContent=g;$('.list').append(h)}
      const b=document.createElement('button');
      for(const [tag,v] of [['small',String(i+1).padStart(2,'0')],['span',entry.title],['small',x[1]+'s']]){
        const a=document.createElement(tag);a.textContent=v;b.append(a);
      }
      b.onclick=()=>go(i);$('.list').append(b);
    });
    detail();
  }
  function go(i){index=Math.max(0,Math.min(run.length-1,i));position=starts[index]+(!flow&&id==='daily'?(index===1?.35+(config.lidDuration||.31)/2:index===3?.71:.001):.001);jump=true;playing=false;detail()}
  function send(now){
    if(!host.isConnected)return;
    raf=requestAnimationFrame(send);
    if(!loaded||now-lastPost<24)return;
    lastPost=now;
    const delta=Math.min(.18,(now-last)/1000)*Number($('#rate').value);last=now;
    if(playing){
      position+=delta;
      if($('#repeat').checked&&playing&&position>=starts[index]+run[index][1]){position=starts[index];jump=true}
      if(position>=duration){position=duration-.001;playing=false}
    }
    const ix=Math.max(0,starts.findLastIndex(x=>x<=position));
    if(ix!==index){index=ix;detail()}
    const dt=Math.max(0,position-starts[index]),s=run[index][5].state;
    $('#clock').value=position;
    set('#elapsed',position.toFixed(2)+' / '+duration.toFixed(2)+' s');
    set('#play',playing?'暂停':'播放');
    let time=position+1;
    if(!flow){
      time=dt+(s.clockOffset||0);
      if(id==='daily'&&index===1)time=(dt-.35)*(config.blink||5)/5+2.2*(config.blink||5)/5;
      if(id==='daily'&&index===3)time=(dt-.45)+Math.min(10,(config.wink||51)*.4);
      time/=config.speed||1;
    }
    const data={type:'carbon-replay',step:s,dt,clock:time*1000,seek:jump||!playing||dirty,freeze:!playing};
    if(!playing&&!jump&&!dirty&&actual)return;
    if(dirty)data.config=config;
    frame.contentWindow.postMessage(data,'*');dirty=jump=false;
  }
  function report(e){
    if(e.source!==frame.contentWindow||e.data?.type!=='carbon-report')return;
    actual=e.data.out;
    set('#actual',(actual.lid||custom.find(x=>x.id===actual.pose)?.name||poses[actual.face]||'闭眼')+(actual.face===run[index][0]?' ✓':' · 已改'));
    set('#speech',actual.speech||'无气泡');set('#extra',[actual.detail,actual.time].filter(Boolean).join(' · '));
  }
  addEventListener('message',report);
  const resize=new ResizeObserver(()=>{
    const side=Math.min($('.stage').clientWidth-32,$('.stage').clientHeight-20,800);
    frame.width=frame.height=Math.max(200,side);jump=true;
  });resize.observe($('.stage'));
  frame.onload=()=>{loaded=true;dirty=jump=true;last=performance.now()};
  if(sourceHTML)frame.srcdoc=sourceHTML;else frame.src='index.html?review=1';
  function exit(apply){
    if(!finish){if(apply){const a=document.createElement('a');a.download='面屏调整.json';a.href=URL.createObjectURL(new Blob([JSON.stringify(config)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}return}
    cancelAnimationFrame(raf);removeEventListener('message',report);resize.disconnect();host.remove();
    finish(apply?config:null,actual?.pose);
  }
  $('#back').onclick=()=>exit(false);$('#accept').onclick=()=>exit(true);
  if(!finish){$('#back').hidden=true;set('#accept','导出调整')}
  set('#tip',finish?'保留后回到工作室，继续改当前表情。不会自动推进真实订单。':'导出 JSON 后可导入工作室继续编辑。');
  $('#flow').onclick=()=>{flow=true;rebuild('normal')};$('#types').onclick=()=>{flow=false;rebuild('daily')};
  dropdown.onchange=()=>rebuild(dropdown.value);
  $('#clock').oninput=e=>{position=Math.min(duration-.001,+e.target.value);playing=false;jump=true};
  $('#play').onclick=()=>{if(position>=duration-.002)position=0;playing=!playing;jump=true};
  $('#prev').onclick=()=>go(index-1);$('#next').onclick=()=>go(index+1);
  $('#again').onclick=()=>{go($('#repeat').checked?index:0);position=starts[index];playing=true};
  $('#color').onchange=e=>{config.theme=config.charm=+e.target.value;choices();dirty=true};
  $('#style').onchange=e=>{config.hair=!!+e.target.value;dirty=true};
  $('#deco').onchange=e=>{config.charm=+e.target.value===4?-1:+e.target.value;dirty=true};
  $('#reset').onclick=()=>{for(const k of Object.keys(config))delete config[k];Object.assign(config,structuredClone(draft));choices();syncPick();dirty=true};
  $('#single').onchange=choices;rebuild('normal');raf=requestAnimationFrame(send);
}
