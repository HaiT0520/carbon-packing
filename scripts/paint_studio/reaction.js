// Extension of the running /face page only. Editor keyframes and offline replay stay independent.
(()=>{
 const send=(route,data)=>fetch('/api/'+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}).catch(()=>{});
 if(params.has('panel')){const beat=()=>send('panel',{});beat();setInterval(beat,1300)}
 document.documentElement.style.touchAction='none';
 let touched=-1000;
 function tap(device){
   const now=performance.now();
   if(now-touched<380||external?.settings?.touch===false)return;
   touched=now;
   send('touch',{device});
 }
 window.panelTap=tap;
 addEventListener('pointerdown',e=>{if(e.isPrimary!==false && e.button===0)tap(e.pointerType==='touch'?'touch':'click')},true);
 addEventListener('touchstart',()=>tap('touch'),{passive:true});
 addEventListener('click',e=>{if(e.button===0)tap('click')},true);
 addEventListener('dblclick',e=>{e.stopImmediatePropagation();e.preventDefault()},true);
 const base=liveUpdate, rawPresent=present;
 let opts={},isShy=false,level=0,last=0;
 function blush(t){
   const dt=clamp((t-last)/170);last=t;
   level+=(Number(isShy)-level)*dt;
   if(level<.002)level=0;
   let el=q('#rose');
   if(!el){
     const html=`<g id="rose" pointer-events="none"><defs><radialGradient id="pinkLight"><stop stop-color="#ff4467" stop-opacity=".73"/><stop offset="1" stop-color="#ff668f" stop-opacity="0"/></radialGradient></defs>`+
       [-1,1].map(a=>`<g transform="translate(${506+a*244} 606)"><ellipse rx="175" ry="94" fill="url(#pinkLight)"/>${[-2,-1,0,1,2].map(i=>`<path d="M${22*i+11} -18 l-23 36" fill="none" stroke="#e24565" stroke-width="5" stroke-linecap="round"/>`).join('')}</g>`).join('')+
       [0,1,2,3].map(()=>'<path class="heart" fill="#fa597f" stroke="#fff5f6" stroke-width="3" d="M0 24C-50 -9 -22 -36 0 -15C22 -36 50 -9 0 24Z"/>').join('')+'</g>';
     svg.insertAdjacentHTML('beforeend',html);el=q('#rose');
   }
   setOpacity(el,level);
   if(!level)return;
   [...el.querySelectorAll('.heart')].forEach((n,i)=>{
     const cycle=(t/1750+i*.27)%1;
     transform(n,`translate(${[117,883,175,825][i]+8*Math.sin(t/400+i)} ${572-cycle*260}) rotate(${i%2?17:-17}) scale(${.6+.4*Math.sin(cycle*Math.PI)})`);
     setOpacity(n,Math.sin(cycle*Math.PI));
   });
   for(const e of eyes){
     transform(e.brow,`translate(${506-e.side*228} ${252+20*level}) scale(${e.side} 1) rotate(${-18*level})`);
     if(level>.48){
       setOpacity(e.open,0); setOpacity(e.closed,0); setOpacity(e.joy,0); setOpacity(e.lidline,1);
       d(e.lidline,'M-193 576Q-178 588 -163 582Q-32 450 121 575Q-27 493 -158 601Q-191 600 -205 568Z');
     }
   }
   transform(q('#mouth'),`translate(116 ${180+4*Math.sin(t/165)}) scale(.77)`);
 }
 present=function(scene,elapsed,t,instant,trigger='',stage=''){
   const oldGaze=cfg.gaze, oldSpeed=cfg.speed;
   if(opts.gaze===false)cfg.gaze=0;
   const r=rawPresent(scene,elapsed,t,instant,trigger,stage);
   cfg.gaze=oldGaze;cfg.speed=oldSpeed;
   if(opts.blink===false && ['idle','think','summary','worry'].includes(r.face)){
     for(const e of eyes){
       setOpacity(e.open,1);setOpacity(e.source,1);setOpacity(e.lidline,0);setOpacity(e.closed,0);
       d(e.reveal,'M-310 290H230V750H-310Z');
     }
   }
   if(opts.bubble===false&&!external?.priority)q('#bubble').hidden=true;
   return r;
 };
 liveUpdate=function(t,instant){
   opts=external.settings||{};
   const l=external.live,fx=external.effect,age=(performance.now()-lastSync)/1000;
   const use=fx&&fx.remaining>age&&(external.control.mode==='live'||['studio','click','touch'].includes(fx.source)||fx.key==='fault');
   isShy=false;
   transform(q('#mouth'),'translate(0 25)');
   let shown;
   if(age>2.5)shown=present(['worry',0,'等一下，正在同步…',['与面屏服务断开']],0,t,instant);
   else if(use){
     isShy=fx.face==='shy';
     shown=present([isShy?'idle':fx.face,0,fx.speech,[]],0,t,instant);
   }else if(external.priority || (external.control.mode==='live'&&l.mapped)){
     isShy=l.face==='shy';
     shown=present([isShy?'idle':l.face,0,l.speech,l.rows,l.eta==null?null:Math.max(0,l.eta-age)],l.elapsed+age,t,instant);
   }else shown=base(t,instant);
   blush(t);
   document.body.dataset.face=isShy?'shy':shown?.face||q('#bubble').dataset.state||'idle';
 };
})();
