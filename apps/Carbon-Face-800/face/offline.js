let mirror=null,active=projectDefaults(),begin=performance.now();
function openMirror(){
  if(mirror&&!mirror.closed){mirror.focus();return;}
  mirror=window.open('','carbon-stage','width=800,height=800');
  if(!mirror){note('请允许打开面屏窗口');return}
  mirror.document.open();
  mirror.document.write(source);
  mirror.document.close();
  mirror.studio.apply(active);
  offlineTick();
}
$('#mirror').onclick=e=>{e.preventDefault();openMirror()};
async function post(key,data){
  if(key==='project'){
    active=clone(data);
    if(mirror&&!mirror.closed)mirror.studio.apply(active);
  }else if(key==='control'){begin=performance.now();offlineTick()}
}
async function publish(manual=true){
  if(manual)previous=active;
  await post('project',obj);note('已更新离线画面');
}
function offlineTick(){
  const dt=(performance.now()-begin)/1000;
  animTime=(control.offset||0)+(control.paused?0:dt);
  const status=$('#liveStatus');
  if(status)status.textContent='离线排练 · '+({demo:'自动演示',manual:'手动排练',live:'待机'}[control.mode]);
  if(mirror&&!mirror.closed)mirror.studio.feed?.({control,age:dt,live:{face:'idle',elapsed:dt,rows:[]}});
}
function poll(){setInterval(offlineTick,200);offlineTick()}
