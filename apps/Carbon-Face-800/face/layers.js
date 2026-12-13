const poses={idle:'日常',wink:'眨单眼',think:'思考',joy:'阶段完成',surprise:'惊讶',worry:'求助',cheer:'欢呼',summary:'清单'};
const parts={hair:['发型与脸型',500,500],cheeks:['腮红',506,609],eye1:['左眼',295,454],'eye-1':['右眼',720,454],brow1:['左眉',278,244],'brow-1':['右眉',734,244],nose:['鼻尖',506,591],mouth:['嘴形',506,722],charm:['小配件',124,199],sparkles:['星光',500,500]};
const neutral={x:0,y:0,scale:1,angle:0,alpha:1};
function projectDefaults(){
  return {version:1,name:'装箱助手',theme:0,hair:true,charm:0,margin:0,period:4,breath:3,blink:5,wink:51,gaze:1,speed:1,
    irisX:0,irisY:0,pupil:1,hue:0,colors:{},bw:408,padding:38,left:false,font:43,small:27,page:2.5,bx:4,by:3,
    layers:Object.entries(parts).map(([id,[name,cx,cy]])=>({id,name,cx,cy,...neutral})),
    expressions:Object.entries(poses).map(([id,name])=>({id,name,base:id,keys:{},duration:2,loop:true,ease:true,speech:''})),
    bindings:{}};
}
function pathD(l){
  const pts=l.points;
  if(!pts?.length)return '';
  const segment=(a,b)=>`C${a.u??a.x} ${a.v??a.y} ${b.i??b.x} ${b.j??b.y} ${b.x} ${b.y}`;
  let out=`M${pts[0].x} ${pts[0].y}`;
  for(let i=1;i<pts.length;i++)out+=segment(pts[i-1],pts[i]);
  return out+(l.closed?segment(pts.at(-1),pts[0])+'Z':'');
}
function sample(l,pose,t){
  const keys=pose?.keys?.[l.id];
  if(!keys?.length)return l;
  const i=keys.findIndex(f=>f.t>=t);
  if(i<=0)return {...l,...keys[i===0?0:keys.length-1]};
  const a=keys[i-1],b=keys[i],v=(t-a.t)/(b.t-a.t);
  const mix=pose.ease?(1-Math.cos(Math.PI*v))/2:v;
  const result={...l};
  for(const k in neutral)result[k]=a[k]+(b[k]-a[k])*mix;
  return result;
}
function layerTransform(l){
  return `translate(${l.x+l.cx} ${l.y+l.cy}) rotate(${l.angle}) scale(${l.scale}) translate(${-l.cx} ${-l.cy})`;
}
function projected(layers,pose,t){
  const lookup=new Map(layers.map(l=>[l.id,sample(l,pose,t)]));
  return layers.map(src=>{
    let l=lookup.get(src.id),a=l,alpha=l.alpha,hidden=l.hidden,tr=layerTransform(l);
    const used=new Set([l.id]);
    while(a.parent&&lookup.has(a.parent)&&!used.has(a.parent)){
      a=lookup.get(a.parent);used.add(a.id);alpha*=a.alpha;hidden||=a.hidden;tr=layerTransform(a)+' '+tr;
    }
    return {l,tr,alpha,hidden};
  });
}
