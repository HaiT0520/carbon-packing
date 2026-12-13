const clamp = v => Math.max(0,Math.min(1,v));
const ease = v => (1-Math.cos(Math.PI*clamp(v)))/2;
const q = s => document.querySelector(s);
const attr = (node,key,value) => {
  if(node.getAttribute(key)!==String(value)) node.setAttribute(key,value);
};
const transform = (node,t) => attr(node,'transform',t);
const d = (node,path) => attr(node,'d',path);
const setOpacity = (node,n) => attr(node,'opacity',clamp(n));
const svg = q('#stage');
let cfg = {theme:0, hair:true, charm:0, margin:0, speed:1, gaze:1};
let H, gap, eyes, dark, p, bg, wide;

const defaults=structuredClone(themes);
function paint(){
  const i=cfg.theme;
  p = {...defaults[i],...cfg.colors?.[i]};
  for(const key of Object.keys(p)) if(key!=='name'&&!/^#[0-9a-f]{6}$/i.test(p[key]))p[key]=defaults[i][key];
  dark = !cfg.hair && i===3;
  bg = cfg.hair||!dark?'#ffecec':p.base;
  document.body.style.background=bg;
  svg.innerHTML = defs(p)+`<defs>
    <linearGradient id="velvet" x2="0" y2="1"><stop stop-color="#963e59"/><stop offset=".65" stop-color="#da626f"/><stop offset="1" stop-color="#ff9491"/></linearGradient>
    <image id="original" href="portrait.png" width="1254" height="1254"/>
    <image id="closedArt" href="blink.png" width="1254" height="1254"/>
    ${tintHair(i)}
    <filter id="cutout" color-interpolation-filters="sRGB">
    <feColorMatrix values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 -5 -1 0 4.72 0"/></filter>
    </defs>
    <g id="portrait">
      <g id="hair">${cfg.hair?`<image href="base.png" x="0" y="0" width="1000" height="1000" ${i?'filter="url(#tone)"':''}/>`:''}</g>
      <g id="cheeks">${[-1,1].map(j=>`<g transform="translate(${506+j*224} 609)">
        <ellipse rx="169" ry="92" fill="url(#cheek)"/>
        ${[-2,-1,0,1,2].map(z=>`<path d="M${24*z+17} -22l-38 46" stroke="${dark?'#ffa4a1':'#ff909c'}" stroke-width="${dark?3:1.7}" stroke-linecap="round"/>`).join('')}</g>`).join('')}</g>
      ${celEye(1)}${celEye(-1)}
      ${[1,-1].map(j=>`<g id="brow${j}"><path fill="${p.brow}" d="M-89 26Q8 -35 71 -10Q83 -3 71 0Q6 -22 -89 26Z"/></g>`).join('')}
      <g id="nose" transform="translate(506 591)"><circle cy="-9" r="7" fill="white" opacity=".8"/><ellipse cy="4" rx="2.3" ry="6" fill="${dark?p.glow:'#c6575d'}"/></g>
      <g id="mouth" transform="translate(0 25)" stroke-linecap="round" stroke-linejoin="round">
        <g id="smile" transform="scale(${U})">${plate('original','M540 844L722 844V910H540Z','smileShape')}</g>
        <path id="lip"/><clipPath id="mouthMask"><path id="lipCut"/></clipPath><g id="inside" clip-path="url(#mouthMask)"><ellipse id="tongue" fill="#ffaba9"/><path id="tooth" fill="#fffcf0"/></g>
      </g>
      <g id="charm">${cfg.charm<0?'':cfg.charm===0?`<g transform="scale(${U}) translate(-173 -284)">${plate('original','M75 360L81 344L114 317L111 252L194 196L270 229L269 315L188 359L148 341L84 374Z','boxShape')}</g>`:charms[cfg.charm]}</g>
      <g id="sparkles">${[0,1,2,3,4,5].map(()=>'<use href="#star" fill="#ffbe4f"/>').join('')}</g>
    </g>`;
  eyes=[1,-1].map(side=>{
    const root=q('#eye'+side);
    const e={root,side,brow:q('#brow'+side)};
    for(let key of ['iris','open','closed','joy','tear','source','sclera','lidline','reveal'])e[key]=root.querySelector('.'+key);
    {
      for(let a of [e.source,e.closed])attr(a,'filter','url(#cutout)');
      const effect=`hue-rotate(${[0,188,86,-40][i]+(cfg.hue||0)}deg)${dark?' brightness(1.35)':''}`;
      e.iris.style.filter=effect;
      e.source.style.filter=dark?'url(#cutout) brightness(2) hue-rotate(-40deg)':'url(#cutout)';
      e.closed.style.filter='url(#cutout) '+effect;
    }
    return e;
  });
  
  document.documentElement.style.setProperty('--accent',['#1f66a5','#905033','#ad3876','#007865'][i]);
  document.documentElement.style.setProperty('--hue',[206,24,325,171][i]);
  size();
  window.mountLayers?.();
}
function size(){
  H=1000; gap=1;wide=0;
  attr(svg,'viewBox','0 0 1000 1000');
  document.documentElement.style.setProperty('--u',Math.min(innerWidth,innerHeight)/1000+'px');
  document.documentElement.style.setProperty('--pad',cfg.margin+'vmin');
  transform(q('#charm'),`translate(${cfg.hair?124:106} ${cfg.hair?199:121}) scale(${cfg.charm===0?1:1.54})`);
}
window.addEventListener('resize',size);
let lastFrame=0;
const weights={think:0,joy:0,worry:0,surprise:0,cheer:0,summary:0};
function frame(t,state,instant=false,poseTuning={}){
  const tune={...cfg,...poseTuning};
  const dt=Math.max(0,t-lastFrame);
  lastFrame=t;
  for (const name in weights) {
    const target=Number(state===name);
    weights[name]+=(target-weights[name])*(instant?1:1-Math.exp(-dt/95));
    if(Math.abs(target-weights[name])<.003)weights[name]=target;
  }
  const {think,joy,worry,surprise,cheer,summary}=weights;
  const focus=think+joy+worry+surprise+cheer+summary;
  const s=t*cfg.speed/1000;
  const breath=Math.sin(s*6.283/(cfg.period||4));
  const pulse=(x,dur)=>x>=0&&x<dur?Math.sin(Math.PI*x/dur)**2:0;
  const blink=state==="blink"?1:Math.max(...[2.2,6.8,7.15,12.9,17.3,21.2,25,30.8,36.2,40,46].map(x=>pulse((s*5/(cfg.blink||5))%50-x,(cfg.lidDuration||.31)*5/(cfg.blink||5))));
  const wink=(1-focus)*Math.max(pulse(s%(cfg.wink||51)-Math.min(10,(cfg.wink||51)*.4),.53),state==='wink'?1:0);
  const look=(start,len)=>ease(((s%14)-start)/.22)-ease(((s%14)-start-len)/.33);
  const dx=cfg.gaze*((1-focus)*(19*look(3.4,1.3)-18*look(8,1.2))+think*(16+9*look(2,2)-19*look(8,2)));
  const dy=cfg.gaze*((1-focus)*(5*look(3.4,1.3)-6*look(8,1.2))-think*13-worry*10);
  const jump=joy*10+cheer*(12+9*Math.sin(s*8));
  const scale=1-cfg.margin*.01;
  transform(q('#portrait'),`translate(500 ${500+breath*(cfg.breath??3)-jump}) scale(${scale}) translate(-500 -500)`);
  const cover=1.064/scale;
  transform(q('#hair'),`translate(500 500) scale(${cover}) translate(-500 -500)`);
  for(const e of eyes){
    const a=e.side;
    const close=clamp(Math.max(blink*(1-joy-surprise-cheer)*(1-wink),a===1?wink:0));
    const cx0=a===1?370:904;
    const lift=(a===1?wink:0);
    const end=577+close*40,ctrl=420+close*(282-131*lift);
    const lid=`M-170 ${end} C-155 ${ctrl} 49 ${ctrl-10} 128 ${end-9}`;
    const offset=`translate(${cx0} 570) scale(${a} 1) translate(0 -570)`;
    transform(e.reveal,offset);
    d(e.reveal,close<.015?'M-310 290H230V750H-310Z':lid+'V739H-170Z');
    setOpacity(e.open,(close>.94?0:1)*(joy>.37?0:1));
    setOpacity(e.source,1-ease(close*5));
    setOpacity(e.closed,close>.94&&lift>.5&&joy<.37&&!dark?1:0);
    setOpacity(e.lidline,(close>.94&&lift>.5&&!dark?0:1)*(joy>.37?0:1)*ease(close*6));
    d(e.lidline,`M-205 ${end-16}Q-182 ${end-7} -170 ${end-7}C-152 ${ctrl-17} 56 ${ctrl-24} 128 ${end-9} C49 ${ctrl} -143 ${ctrl+14} -165 ${end+7}Q-196 ${end+9} -213 ${end-1}Q-194 ${end+2} -183 ${end-2}Z`);
    setOpacity(e.joy,joy>.37?1:0);
    transform(e.joy,`translate(-22 -6) scale(${.92*(tune.joySize||1)*(.95+.05*joy)})`);
    setOpacity(e.tear,worry);
    const moveX=dx*.68+(cfg.irisX||0),moveY=dy*.6+(cfg.irisY||0);
    const pupil=cfg.pupil||1;
    const cx=a===1?370:904;
    transform(e.iris,`translate(${cx+moveX} ${580+moveY}) scale(${pupil}) translate(${-cx} -580)`);
    setOpacity(e.sclera,1);
    transform(e.brow,`translate(${506-a*228} ${252-14*surprise+22*worry+think*(a===1?-6:15)}) scale(${a} 1) rotate(${think*a*12-worry*21+joy*5})`);
  }
  setOpacity(q('#cheeks'),.76+.22*(joy+cheer+wink));
  const open=clamp(joy+cheer+surprise);
  const happy=clamp(joy+cheer);
  const w=(52-20*think-34*surprise-5*joy+14*cheer+wink*4-15*worry)*(tune.mouthWidth||1);
  const depth=(joy*41+cheer*(72+3*Math.sin(s*7))+surprise*39)*(tune.mouthOpen||1);
  const bend=29-25*think-52*worry-28*open;
  const y=686-depth*.32;
  const intensity=dark||!cfg.hair||tune.mouthWidth&&tune.mouthWidth!==1?1:clamp((focus-summary)*1.5);
  setOpacity(q('#smile'),1-intensity);
  setOpacity(q('#lip'),intensity);
  for(const el of [q('#lip'),q('#inside')])transform(el,`translate(506 ${y})`);
  const edge=surprise*.55+happy*.11;
  const top=bend*.68+happy*10-surprise*depth*.56;
  const path=`M${-w} 0 C${-w*(1-edge)} ${top} ${w*(1-edge)} ${top} ${w} 0 C${w*(1-.29*happy)} ${bend*.67+depth} ${-w*(1-.29*happy)} ${bend*.67+depth} ${-w} 0Z`;
  d(q('#lip'),path);d(q('#lipCut'),path);
  attr(q('#lip'),'fill',open>.04?'url(#velvet)':'none');
  attr(q('#lip'),'stroke',dark?p.glow:'#ad445b');attr(q('#lip'),'stroke-width',dark?4.3:3);
  const tongue=q('#tongue');
  attr(tongue,'cy',depth*.92);attr(tongue,'rx',w*.93);attr(tongue,'ry',depth*.56);
  d(q('#tooth'),`M${-w} 0 Q0 ${top+15} ${w} 0V-22H${-w}Z`);
  setOpacity(q('#tooth'),cheer);setOpacity(q('#inside'),open);
  const stars=q('#sparkles');
  setOpacity(stars,cheer+.6*joy);
  Array.from(stars.children).forEach((star,i)=>{
    const x=[108,803,378,626,891,206][i];
    const y=H*[.65,.76,.28,.70,.41,.86][i];
    transform(star,`translate(${x} ${y+7*Math.sin(s*4+i)}) scale(${1.05+.35*Math.sin(s*5+i)})`);
  });
}
