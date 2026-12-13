const params = new URLSearchParams(location.search);
const scenes=[
  ['idle',6], ['think',8,'让我把杯子放稳～',['装箱中 · 已装 1/3 件','杯子 · 餐具','80 × 80 × 95 mm'],8],
  ['joy',1.5,'物品都放好啦！',['装箱完成 · 已装 3/3 件']],
  ['surprise',1.25,'咦，有点松！',['稳固测试 · 需调整']],
  ['worry',4,'帮我扶一下箱子吧',['等待协助 · 暂停中']],
  ['think',5,'再检查一次吧',['已补填 · 复测中'],5],
  ['joy',1.2,'稳稳的！',['复测通过']],
  ['cheer',2.3,'装箱完成啦！',['本单共 3 件']],
  ['summary',8,'都装好啦～',['杯子 · 餐具 · 80×80×95 mm','画册 · 图书 · 210×140×12 mm','积木 · 玩具 · 50×50×50 mm']],
  ['idle',4],['wink',0]
];
let mode=params.get('mode')||'idle', since=performance.now(),paused=false;
cfg.theme=Math.max(0,Math.min(3,Number(params.get('theme'))||0));
cfg.charm=params.has('charm')?Math.min(3,Math.max(-1,Number(params.get('charm')))):cfg.theme;
cfg.hair=params.get('hair')!=='0';
cfg.margin=Math.min(8,Math.max(0,Number(params.get('margin'))||0));
paint();
function update(t,instant=false){
  if(external)return liveUpdate(t,instant);
  if(cursor)return;
  let elapsed=Math.max(0,(t-since)/1000);
  let scene=scenes.find(x=>x[0]===mode)||scenes[0];
  if(mode==='demo'){
    const run=stepsFor("retry",project);
    elapsed%=run.reduce((sum,s)=>sum+s[1],0);
    for(const s of run){
      if(elapsed<s[1])return renderTrace(s[5].state,elapsed,t,instant);
      elapsed-=s[1];
    }
  }else if(scene[1])elapsed%=scene[1];
  present([...scene.slice(0,4),scene[4]?scene[4]-elapsed:null],elapsed,t,instant);
}
function switchMode(name){
  mode=name;since=performance.now();
}
function apply(changes){Object.assign(cfg,changes);paint()}
addEventListener('keydown',e=>{
  if(e.repeat||external&&e.key.toLowerCase()!=='f')return;
  const k=e.key.toLowerCase();
  if('1234'.includes(k)&&k.length===1)apply({theme:+k-1,charm:+k-1});
  if(k==='h')apply({hair:!cfg.hair});
  if(k==='a')apply({charm:(cfg.charm+2)%5-1});
  if(k==='f')document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
  if(k==='d')switchMode('demo');
  if(k==='0')switchMode('idle');
  if(k==='arrowright')switchMode(scenes[(scenes.findIndex(x=>x[0]===mode)+1)%scenes.length][0]);
});
addEventListener('dblclick',()=>document.documentElement.requestFullscreen());
function loop(now){
  if(!paused && now-lastFrame>1000/50) update(now);
  requestAnimationFrame(loop);
}
update(since,true);
requestAnimationFrame(loop);
