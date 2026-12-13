const $=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)];
const names={idle:'日常',shy:'害羞',wink:'眨眼',think:'思考',joy:'笑眼',surprise:'惊讶',worry:'求助',cheer:'欢呼',summary:'清单'};
const source={studio:'工作室',touch:'触摸',click:'点击',http:'HTTP',packing:'装箱接口',jsonl:'文件事件',console:'调试台',grasp:'抓取动作',editor:'角色编辑'};
const clone=structuredClone;
let settings,options,state,timer,dirty=false,saving=Promise.resolve();
function toast(text){
 $('#toast').textContent=text;$('#toast').hidden=false;
 clearTimeout(timer);timer=setTimeout(()=>$('#toast').hidden=true,2300)
}
async function api(path,data){
 const resp=await fetch('/api/'+path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});
 const r=await resp.json();
 if(!resp.ok)throw Error(r.error||resp.status);
 return r;
}
async function send(path,data,success){
 try{const r=await api(path,data);if(r.ok===false)throw Error(r.reason);if(success)toast(success);await poll();return r}
 catch(e){toast('操作未执行 · '+e.message)}
}
function go(id){
 for(const el of all('main,#design'))el.hidden=el.id!==id;
 for(const b of all('[data-page]'))b.classList.toggle('active',b.dataset.page===id);
 if(id==='design'&&!$('#editor').hasAttribute('src'))$('#editor').src='/editor';
 window.scrollTo(0,0);
}
all('[data-page],[data-goto]').forEach(b=>b.onclick=()=>go(b.dataset.page||b.dataset.goto));
go('home');
function icon(face,i){
 const tones=['#b7bafa','#ffaac3','#91dfcf','#b1caff','#ffd396','#b4e5ff','#c3b3f6','#ffca8a'];
 const eye={idle:'M-11 -4v5',shy:'M-16 0q5 -7 10 0',wink:'M-16 0l9 -2 -8 -3',think:'M-12 -6v4',joy:'M-16 -6l9 5 -9 5',surprise:'M-11 -6v6',worry:'M-15 -1l9 -4',cheer:'M-16 0q5 -9 10 0'}[face];
 const mouth=({shy:'M-4 7q4 5 8 0',think:'M-3 7h6',worry:'M-5 10q5 -5 10 0',surprise:'M-3 7a3 4 0 1 0 6 0a3 4 0 1 0 -6 0',joy:'M-5 6q5 11 10 0Z',cheer:'M-6 6q6 13 12 0Z'})[face]||'M-5 6q5 6 10 0';
 return `<svg viewBox="-32 -23 64 46" aria-hidden="true"><rect x="-25" y="-18" width="50" height="36" rx="15" fill="${tones[i]}"/><g stroke="#302942" stroke-width="3.3" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="${eye}"/><path transform="scale(-1 1)" d="${face==='wink'?'M-11 -5v6':eye}"/><path stroke-width="2.1" d="${mouth}"/></g>${face==='shy'?'<path fill="#fa587d" d="M13 -13C0 -20 10 -27 13 -21C19 -28 26 -19 13 -13"/><path stroke="#e34973" stroke-width="2" d="M-15 4l-3 5m7 -5l-3 5m29 -5l-3 5m7 -5l-3 5"/>':''}${face==='cheer'?'<path fill="#fff3bc" d="M20 -23L23 -16L30 -13L23 -10L20 -3L17 -10L10 -13L17 -16Z"/>':''}</svg>`
}
function cue(face,line){
 const obj={face};if(line)obj.text=line;
 return send('cue',obj,face==='auto'?'已撤回临时画面':names[face]+' · 已发送')
}
for(const [i,k] of Object.keys(names).slice(0,8).entries()){
 const b=document.createElement('button');b.dataset.face=k;b.innerHTML=icon(k,i)+names[k];b.onclick=()=>cue(k,$('#words').value.trim());$('#faces').append(b)
}
$('#say').onclick=()=>$('#words').value.trim()?cue('idle',$('#words').value.trim()):toast('请先填写气泡文案');
$('#words').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)$('#say').click()};
$('#try').onclick=()=>send('touch',{device:'click'},'已模拟触摸');
$('#clear').onclick=()=>cue('auto');
for(const [k,v] of Object.entries(traces))$('#branch').add(new Option(v.title,k));
$('#demo').onclick=()=>send('control',{mode:'demo',branch:$('#branch').value,offset:0,index:0,paused:false},'排练已上屏');
$('#back').onclick=()=>send('control',{mode:'live'},'已回到真实模式');
function save(){
 const snapshot=clone(settings);
 $('#saved').textContent='保存中…';
 saving=saving.then(async()=>{
  try{await api('settings',snapshot);$('#saved').textContent='已自动保存';return true}
  catch(e){toast(e.message);$('#saved').textContent='保存失败';return false}
 });
 return saving;
}
function controls(){
 all('[data-cfg]').forEach(box=>{
   box.checked=settings[box.dataset.cfg];
   box.onchange=()=>{settings[box.dataset.cfg]=box.checked;save()}
 });
 $('#shyText').value=settings.shyText;
 $('#seconds').value=settings.seconds;
 $('#duration').textContent=settings.seconds+' 秒';
 $('#seconds').oninput=e=>$('#duration').textContent=e.target.value+' 秒';
 $('#seconds').onchange=e=>{settings.seconds=+e.target.value;save()};
 $('#shyText').onchange=e=>{settings.shyText=e.target.value;save()};
}
function rules(data){
 $('#rules').replaceChildren();
 for(const [key,name] of options.rules){
  const row=document.createElement('div');row.className='rule';row.dataset.key=key;
  const label=document.createElement('div');label.textContent=name;
  const sm=document.createElement('small');sm.textContent=key;label.append(sm);
  const sel=document.createElement('select');sel.setAttribute('aria-label',name+'表情');
  sel.add(new Option('沿用原版',''));
  for(const [id,caption] of Object.entries(names)){
   if(['check_failed','fault','failed','help','paused','cancelled'].includes(key)&&!['worry','surprise'].includes(id))continue;
   if(['joy','cheer','summary'].includes(id)&&!['stage_completed','task_completed'].includes(key))continue;
   sel.add(new Option(caption,id))
  }
  sel.value=data[key].face;
  const text=document.createElement('input');text.maxLength=120;text.placeholder='沿用原始文案';text.value=data[key].text;
  const play=document.createElement('button');play.textContent='▷';play.title='临时试播到面屏';
  play.onclick=()=>cue(sel.value||({task_completed:'cheer',stage_completed:'joy',check_failed:'surprise',failed:'worry',paused:'worry',help:'worry',cancelled:'worry',fault:'worry'})[key]||'think',text.value||name);
  row.append(label,sel,text,play);$('#rules').append(row)
 }
}
$('#reset').onclick=()=>{rules(options.defaults.rules);toast('已载入原始规则，保存后生效')};
$('#apply').onclick=async()=>{
 const previous=settings.rules;
 settings.rules=Object.fromEntries(all('#rules .rule').map(r=>[r.dataset.key,{face:r.querySelector('select').value,text:r.querySelector('input').value}]));
 if(await save())toast('规则已生效');else settings.rules=previous
};
const sampleItem={id:'cup',name:'杯子',category:'餐具',size_mm:[80,80,95]};
const samples=[
 ['开始订单','task_started',{items_total:1,items_done:0}],['选择箱型','stage_started',{stage:'选箱',stage_id:'box'}],
 ['装箱规划','stage_started',{stage:'装箱规划',stage_id:'plan'}],['放置物品','step_started',{stage:'装箱',item:sampleItem,step_remaining_s:8}],
 ['放置确认','item_placed',{item:sampleItem}],['阶段完成','stage_completed',{stage:'装箱',stage_id:'pack'}],
 ['稳固未通过','check_failed',{stage:'稳固测试'}],['等待帮助','help',{hint:'需要补填'}],['继续','resumed',{}],
 ['补填','adjusting',{action:'补填泡棉'}],['复测通过','stage_completed',{stage:'复测',stage_id:'retry',test_passed:true}],
 ['整单完成','task_completed',{items:[sampleItem]}]];
samples.forEach(([title],i)=>$('#sample').add(new Option((i+1)+' · '+title,i)));
function example(){
 const i=+$('#sample').value;
 $('#payload').value=JSON.stringify({task_id:'demo-001',seq:i+1,event:samples[i][1],...samples[i][2]},null,2)
}
$('#sample').onchange=example;example();
$('#next').onclick=()=>{$('#sample').selectedIndex=(+$('#sample').value+1)%samples.length;example()};
$('#test').onclick=async()=>{
 try{const r=await api('sandbox',JSON.parse($('#payload').value));$('#result').textContent=(r.accepted?'已接收':'已忽略，请检查任务号与序号')+' · '+names[r.state.face]+'\n'+JSON.stringify(r.state,null,2)}
 catch(e){$('#result').textContent=e.message}
};
$('#copy').onclick=async()=>{
 try{
  const data=JSON.stringify(JSON.parse($('#payload').value)).replaceAll("'","'\\''");
  await navigator.clipboard.writeText("curl --noproxy '*' -H 'Content-Type: application/json' -d '"+data+"' "+location.origin+"/api/events");toast('已复制标准接口示例，未发送')
 }catch(e){toast(e.message)}
};
$('#download').onclick=()=>{
 const a=document.createElement('a');a.download='carbon-events.json';
 a.href=URL.createObjectURL(new Blob([JSON.stringify(state.history,null,2)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
};
let historyId='';
function display(d){
 $('#online').classList.toggle('off',!d.online);$('#online').textContent=d.online?'面屏在线':'面屏未连接';
 const mode=({demo:'自动排练',manual:'手动排练',live:'真实模式'})[d.control.mode];
 const actual=$('#mirror').contentDocument?.body?.dataset.face;
 const key=actual||d.effect?.face||d.live.face;
 $('#now').textContent=(names[key]||'日常')+' · '+mode;
 all('#faces button').forEach(b=>b.classList.toggle('active',b.dataset.face===key));
 $('#source').textContent=d.effect?(source[d.effect.source]||d.effect.source):d.control.mode!=='live'?'排练中':!d.settings.follow?'联动已关闭':d.live.task_id?(d.live.stage||'订单')+' · '+d.live.task_id:'等待上游事件';
 $('#device').textContent='触屏'+d.device;$('#count').textContent=d.touches+' 次';
 $('#feed').textContent=(d.settings.follow?'跟随已开':'跟随已关')+' · '+(source[d.source]||'等待上游')+' · '+(d.raw.stage||d.raw.event);
 $('#health').textContent=(d.online?'面屏在线':'未收到面屏心跳')+' · '+mode+' · 最近订单 '+(d.raw.task_id||'无')+' / seq '+d.raw.seq;
 const id=JSON.stringify(d.history);
 if(id!==historyId){
  historyId=id;$('#history').replaceChildren();
  if(!d.history.length)$('#history').textContent='暂无记录';
  for(const [at,src,event,detail] of d.history){
   const row=document.createElement('div');row.className='log';
   for(const [tag,text] of [['span',at],['b',source[src]||src],['div',event]]){
    const el=document.createElement(tag);el.textContent=text;row.append(el)
   }
   const small=document.createElement('small');small.textContent=detail;row.lastChild.append(small);$('#history').append(row)
  }
 }
}
async function poll(){
 try{
  if(!options)options=await api('options');
  state=await api('studio?rev='+(state?.revision||0));
  if(!settings){settings=clone(state.settings);controls();rules(settings.rules)}
  display(state)
 }catch(e){$('#online').textContent='服务离线';$('#online').classList.add('off')}
}
poll();setInterval(poll,650);
