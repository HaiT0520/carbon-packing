// Both the face and its inspector use snapshots computed by server.Order.
function splitText(text,max){
  const out=[];let line='',n=0;
  for(const c of String(text)){
    const w=c.charCodeAt(0)<128?.58:1;
    if(n+w>max){out.push(line);line='';n=0;}
    line+=c;n+=w;
  }
  return [...out,line];
}
function bindKey(event,stage,face){
  // A timed transition must not keep the previous phase's expression override.
  if(event==='task_completed'||event==='stage_completed'&&face!=='joy'||event==='check_failed'&&face==='worry')return face;
  return event||face;
}
function expressionFor(config,event,stage,face){
  const key=bindKey(event,stage,face), b=config.bindings;
  return config.expressions.find(p=>p.id===(b[key+':'+stage]||b[key]||b[face]||face));
}
function detailsFor(config,pose,rows){
  return (pose?.rows?.trim()?pose.rows.split('|'):rows||[]).flatMap(x=>splitText(x,Math.floor(540/config.small)));
}
function stepsFor(id,config){
  return (traces[id]||traces.normal).rows.map(row=>{
    const s={...row.state};
    const pose=expressionFor(config,s.event,s.stage,s.face);
    let duration=row.duration;
    if(s.face==='summary'){
      const length=Math.max(5,detailsFor(config,pose,s.rows).length*config.page+3);
      if(row.expected==='idle')s.elapsed=length+.02;
      else duration=length;
    }
    return [row.expected,duration,row.title,s.rows,s.eta,{...row,state:s}];
  });
}
const branchNames=Object.fromEntries(Object.entries(traces).map(([id,r])=>[id,r.title]));
