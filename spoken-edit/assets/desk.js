'use strict'
const $=id=>document.getElementById(id), v=$('film'),audio=new Audio(), memo=$('memo')
let picture,shotIndex=-1,C={},subTrack,P,S,R,T,current,all=false,stage=1,stop=Infinity,cam=false,historyEdits=[],locked=false,noticeTimer,mark=0,options
const preset={track:'off',voice:100,room:100,food:100,bgm:26,duck:true,lift:true,fade:true,protect:true,recut:false}
function say(text){$('notice').hidden=false;$('notice').textContent=text;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>$('notice').hidden=true,4500)}
function btn(label,fn,cls=''){const b=document.createElement('button');b.textContent=label;b.className=cls;b.onclick=fn;return b}
function fmt(ms){const h=Math.floor(ms/3600000);return String(h).padStart(2,'0')+new Date(ms).toISOString().slice(13,23)}
const frames=r=>Math.round((r.end-r.start)*.03)
function texts(id){return S.captionEdits?.[id]||(C[id]||[]).map(line=>line[2])}
function subtitle(id){return texts(id).filter(Boolean).join('　')||(R[id].kind==='场务'?'［现场记录 · 不上字幕］':C[id]?'［无字幕］':'［普通话字幕待补］')}
function draftLines(){return Array.from($('cueInputs').querySelectorAll('input'),el=>el.value.trim())}
function dirty(){return stage===1&&$('source').dataset.id===current&&
 (memo.value!==(S.notes[current]||'')||JSON.stringify(draftLines())!==JSON.stringify(texts(current)))}
function captions(){
 if(!subTrack)subTrack=v.addTextTrack('subtitles','普通话字幕','zh-Hans')
 subTrack.mode='hidden'
 for(const cue of Array.from(subTrack.cues||[]))subTrack.removeCue(cue)
 let f=0
 for(const id of stage===1?[current]:S.order){
  const r=R[id],delta=stage===1?(cam?P.sources[r.source].offset:0):Math.round(f*1000/30)-r.start
  f+=frames(r)
  const end=stage===1?(cam?P.sources[P.sources[r.source].alt].duration:r.end):Math.round(f*1000/30)
  const lines=stage===1?draftLines():texts(id)
  ;(C[id]||[]).forEach(([a,b],i)=>{
   const t=lines[i],x=Math.max(0,a+delta),y=Math.min(end,b+delta)
   if(!t||y<=x)return
   const cue=new VTTCue(x/1000,y/1000,t.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;'))
   subTrack.addCue(cue)
  })
 }
 subTrack.mode='showing'
}
function subEditor(id){
 const r=R[id],slot=$('cueInputs')
 slot.replaceChildren()
 $('subBox').hidden=!C[id]?.length
 $('save').textContent=C[id]?.length?'保存字幕和意见':'保存意见'
 const lines=texts(id)
 ;(C[id]||[]).forEach(([a,b],i)=>{
  const label=document.createElement('label'),input=document.createElement('input')
  const offset=cam?P.sources[r.source].offset:0
  input.value=lines[i];input.maxLength=120;input.placeholder='本条不显示'
  input.oninput=()=>{captions();$('status').textContent='字幕有修改 · 待保存'}
  label.append(btn(fmt(Math.max(0,a+offset)).slice(a+offset>=3600000?0:3),()=>{
    v.currentTime=Math.max(0,a+offset)/1000;v.play()
  }),input);slot.append(label)
 })
}
function snapCaptions(){
 const edits={...S.captionEdits}
 if(stage===1&&$('source').dataset.id===current&&C[current]){
  const lines=draftLines()
  if(lines.some((v,i)=>v!==C[current][i][2]))edits[current]=lines
  else delete edits[current]
 }
 return edits
}
const snap=()=>({mode:S.mode,order:S.order.slice(),notes:{...S.notes},captionEdits:snapCaptions()})
const safe=(fn)=>async(...args)=>{try{await fn(...args)}catch(err){say(err.message)}}
async function req(path,body,file){
 let res=await fetch(path,body?{method:'POST',headers:{'X-Studio':'local',...(file?{'X-Name':encodeURIComponent(file.name),'X-Revision':String(S.rev)}:{'Content-Type':'application/json'})},body:file||JSON.stringify({...body,rev:S.rev})}:{cache:'no-store'})
 let x=await res.json();if(!res.ok)throw Error(x.error||'请刷新重试');return x
}
async function send(path,body={},file){
 if(locked)throw Error('正在处理，请稍候')
 locked=true;$('status').textContent='正在保存…';memo.readOnly=true;for(const el of document.querySelectorAll("#cueInputs input"))el.readOnly=true
 try{
 let d=await req(path,body,file)
 if(d.job.busy){
  let j=d.job
  while(j.busy){$('status').textContent=j.message;await new Promise(r=>setTimeout(r,400));j=await req('/job')}
  d=await req('/data')
  if(j.message.startsWith('处理失败'))throw Error(j.message)
 }
 if(d.job.message.startsWith('处理失败')&&['/timeline','/clips'].includes(path))throw Error(d.job.message)
 S=d.state;T=d.tracks;picture=d.picture;$('status').textContent='已保存到本机';nav()
 return d.job.message
 }catch(e){$('status').textContent='未保存，请检查';throw e}finally{locked=false;memo.readOnly=false;for(const el of document.querySelectorAll("#cueInputs input"))el.readOnly=false}
}
const dialog=$('generalDialog'),generalText=$('generalText')
let editingGeneral=null
function generalTitle(x){
 const step=['','原片审稿','纯口播','配乐试听','完整预剪'][x.phase]
 return x.pictureName||[step,x.version||x.mode].filter(Boolean).join(' · ')
}
function generalInfo(){
 const items=S.general||[]
 $('generalOpen').disabled=false
 $('generalOpen').textContent='总体意见'+(items.length?' · '+items.length:'')
 $('generalContext').textContent=generalTitle(editingGeneral||{phase:stage,version:S.version,mode:S.mode,pictureName:stage===4?picture?.name:''})
 $('cancelEdit').hidden=!editingGeneral
 $('generalSave').textContent=editingGeneral?'保存修改':'保存总体意见'
 $('generalList').replaceChildren()
 for(const x of [...items].reverse()){
  const entry=document.createElement('article'),meta=document.createElement('div'),caption=document.createElement('small'),text=document.createElement('p'),space=document.createElement('span')
  meta.className='line';space.className='grow'
  caption.textContent=generalTitle(x)+'　'+(x.modified?'已编辑 · ':'')+(x.modified||x.created).slice(0,16).replace('T',' ')
  text.textContent=x.text
  meta.append(caption,space,btn('编辑',()=>{
   if(locked||generalText.value.trim()&&!confirm('放弃尚未保存的文字，编辑这条意见吗？'))return
   editingGeneral=x;generalText.value=x.text;generalInfo();dialog.scrollTop=0;generalText.focus()
  }))
  entry.append(meta,text);$('generalList').append(entry)
 }
}
function closeGeneral(){
 if(locked)return
 if(generalText.value!==(editingGeneral?.text||'')&&!confirm('总体意见还没有保存，确认放弃这次输入吗？'))return
 generalText.value='';editingGeneral=null;dialog.close()
}
$('generalOpen').onclick=()=>{
 if(locked)return
 v.pause();audio.pause();generalInfo();$('generalMessage').textContent=''
 dialog.showModal();dialog.scrollTop=0;generalText.focus()
}
$('generalClose').onclick=closeGeneral
dialog.oncancel=e=>{e.preventDefault();closeGeneral()}
$('cancelEdit').onclick=()=>{if(!locked){editingGeneral=null;generalText.value='';generalInfo();$('generalMessage').textContent=''}}
generalText.oninput=()=>{$('generalMessage').textContent=generalText.value.length+' / 6000'}
$('generalSave').onclick=async()=>{
 if(locked)return
 const text=generalText.value.trim()
 if(!text){$('generalMessage').textContent='先写下你的想法';generalText.focus();return}
 generalText.readOnly=true
 try{
  await send('/general',{stage,pictureName:picture?.name,id:editingGeneral?.id,text})
  editingGeneral=null;generalText.value='';generalInfo()
  $('generalMessage').textContent='已保存到本机';generalText.focus()
 }catch(e){$('generalMessage').textContent=e.message}finally{generalText.readOnly=false}
}
function nav(){
 $('handoff').disabled=!S.order.length
 generalInfo()
 for(let i=1;i<=3;i++){$('s'+i).disabled=i>S.phase;$('s'+i).classList.toggle('on',stage===i)}
 $('s4').disabled=!picture;$('s4').classList.toggle('on',stage===4);$('finished').hidden=stage!==4
 $('editor').hidden=stage!==1;$('review').hidden=stage!==2;$('music').hidden=stage!==3
 for(const a of document.querySelectorAll('.subDown'))a.hidden=!Object.keys(C).length
 $('approve').textContent=S.phase===2?'确认纯口播，进入配乐':'回到配乐'
}
function original(){
 audio.pause();v.muted=false
}
v.onplay=()=>audio.pause()
function watch(path,at,until,play){
 v.pause();original();stop=until
 if(v.getAttribute('src')!==path)v.src=path
 v.currentTime=at
 if(stage===4){if(subTrack)subTrack.mode='disabled'}else captions()
 if(play)v.play().catch(e=>{if(e.name!=='AbortError')say('点播放器开始回听')})
}
function tick(){
 if(stage===1&&!v.paused&&v.currentTime>=stop){v.pause()}

 if(stage===4&&picture)paintShot()
 requestAnimationFrame(tick)
}
function focusRow(id,play=true,alt=false){
 if(locked)return
 if(dirty()){safe(async()=>{await send('/edit',noteSnapshot());focusRow(id,play,alt)})();return}
 $('source').dataset.id=id
 current=id;cam=alt
 const r=R[id],s=P.sources[r.source],x=alt?s.offset:0,src=alt?s.alt:r.source,info=P.sources[src]
 const a=Math.max(0,r.start+x),b=Math.min(info.duration,r.end+x)
 $('camera').textContent=info.cam+'  '+fmt(a)+' – '+fmt(b)
 $('source').textContent=[id,info.path,info.fps+' fps',r.kind,r.group].join('  ·  ')
 subEditor(id);$('quote').textContent='原声听写　'+r.text
 $('alt').hidden=!(s.alt&&r.start+s.offset<P.sources[s.alt].duration&&r.end+s.offset>0)
 $('alt').textContent=cam?'回主机位':'看 B 机位'
 $('label').textContent='本句意见';memo.value=S.notes[id]||'';$('memoTip').textContent='意见随编号保存在本机'
 $('variants').replaceChildren()
 const pos=S.order.indexOf(id)
 if(pos>=0){
  for(const t of P.rows.filter(t=>t.group===r.group&&!S.order.includes(t.id))){
   $('variants').append(btn('换成 '+t.id,()=>change(S.order.map(i=>i===id?t.id:i),'自由编排',t.id)))
  }
 }else $('variants').append(btn('＋ 加入顺序',()=>change([...S.order,id])))
 watch('/media/'+src,a/1000,b/1000,play);draw()
}
function draw(){
 $('srt').hidden=all||!Object.keys(C).length||!S.order.length
 $('all').classList.toggle('on',all);$('selected').classList.toggle('on',!all)
 $('csv').href=all?'/all.csv':'/order.csv'
 $('csv').download=all?'原片时间码.csv':'当前选句.csv'
 $('all').textContent='原片时间码 · '+P.rows.length
 $('selected').textContent='当前顺序 · '+S.order.length
 $('undo').disabled=!historyEdits.length
 for(const b of $('modes').querySelectorAll('button:not(#undo)'))b.classList.toggle('on',b.textContent===S.mode)
 const l=$('list'),top=l.scrollTop;l.replaceChildren()
 const q=$('search').value.trim().toLowerCase(),k=$('kind').value
 const items=all?P.rows:S.order.map(i=>R[i])
 items.forEach(r=>{
  const id=r.id,n=S.order.indexOf(id)
  if((k&&r.kind!==k)||![subtitle(id),r.text,r.group,r.source,r.id].join(' ').toLowerCase().includes(q))return
  let el=document.createElement('div');el.className='row'+(id===current?' active':'');el.dataset.id=id
  const index=document.createElement('div');index.className='index';index.textContent=n<0?'·':String(n+1).padStart(2,'0')
  const body=btn('',()=>focusRow(id),'body'),small=document.createElement('small'),tag=document.createElement('b')
  tag.textContent=id+'  '+r.group+(S.notes[id]?' • 有意见':'')
  small.append(tag,fmt(r.start).slice(r.start>=3600000?0:3)+' – '+fmt(r.end).slice(r.end>=3600000?0:3)+'  ·  '+r.kind)
  body.append(small,subtitle(id))
  const tools=document.createElement('div');tools.className='tools'
  if(!all)for(const delta of [-1,1]){
   const b=btn(delta<0?'↑':'↓',()=>{let a=S.order.slice();a.splice(n,1);a.splice(n+delta,0,id);change(a,'自由编排',id)})
   b.disabled=n+delta<0||n+delta>=items.length;b.title=delta<0?'上移':'下移';tools.append(b)
  }
  const toggle=btn(n<0?'＋':(all?'✓':'−'),()=>change(n<0?[...S.order,id]:S.order.filter(i=>i!==id),'自由编排',id),'add')
  toggle.title=n<0?'加入顺序':'移出顺序';tools.append(toggle);el.append(index,body,tools);l.append(el)
 })
 if(!l.children.length)l.append(btn('查看全部原片',()=>tab(true)))
 l.scrollTop=top
 const total=S.order.reduce((a,i)=>a+frames(R[i]),0)
 $('count').textContent=S.order.length+' 段   ·   预计时长'
 $('total').textContent=fmt(Math.round(total*1000/30))
 $('go').disabled=!S.order.length;$('go').textContent=S.phase===1?'确认选句，生成纯口播':'查看本版纯口播'
}
function tab(flag){all=flag;$('search').value='';$('kind').value='';draw();$('list').scrollTop=0}
function noteSnapshot(){let d=snap();if(stage===1)d.notes[current]=memo.value;return d}
const change=safe(async(order,mode='自由编排',id=current)=>{
 if(locked)return
 const old=noteSnapshot(),reset=order.join('|')!==S.order.join('|')
 if(S.phase>1&&reset&&!confirm('修改选句会返回审稿阶段，原版文件会保留。继续吗？'))return
 await send('/edit',{...old,mode,order})
 historyEdits.push(old);focusRow(id,false)
})
function paintShot(){
 const f=Math.min(picture.frames-1,Math.floor(v.currentTime*picture.fps+.0001))
 const i=picture.shots.findIndex(x=>x.start<=f&&x.end>f)
 if(i===shotIndex||i<0)return
 shotIndex=i
 const x=picture.shots[i]
 $('source').textContent=picture.name+'  ·  '+x.source
 $('quote').textContent=String(i+1).padStart(2,'0')+'　'+x.name
 $('camera').textContent=fmt(x.start*1000/picture.fps)+' – '+fmt(x.end*1000/picture.fps)
 const list=$('shots')
 Array.from(list.children).forEach((b,n)=>b.classList.toggle('on',i===n))
 const el=list.children[i]
 if(!v.paused&&el&&!el.hidden&&list.offsetHeight){
  const offset=el.getBoundingClientRect().top-list.getBoundingClientRect().top
  if(offset<0||offset+el.offsetHeight>list.clientHeight)list.scrollTop+=offset
 }
}
function filterShots(key){
 for(const id of ['allShots','foodShots','changesOnly','shotNotes'])$(id).classList.toggle('on',key===id)
 $('shots').hidden=key==='shotNotes';$('endNotes').hidden=key!=='shotNotes'
 Array.from($('shots').children).forEach((b,n)=>b.hidden=key==='foodShots'&&picture.shots[n].kind!=='菜品'||key==='changesOnly'&&!picture.shots[n].change)
 $('shots').scrollTop=0
}
function finished(){
 const info=picture
 $('alt').hidden=true;$('repeat').textContent='↺　从头看'
 $('memoTip').textContent='点击输入框暂停并锁定时间'
 $('status').textContent=info.changed?'选句、字幕或配乐已有更新 · 此处为上版预剪':'完整预剪 · 待审片'
 $('stats').textContent=fmt(info.frames*1000/info.fps).slice(3,8)+'  ·  '+info.shots.length+' 镜'
 $('foodShots').textContent='只看菜品 · '+info.shots.filter(x=>x.kind==='菜品').length
 for(const [id,ext] of [['getMovie','mp4'],['getSubs','srt'],['getCuts','csv']])$(id).download=info.name+'.'+ext
 const changed=info.shots.filter(x=>x.change)
 $('changesOnly').hidden=!changed.length;$('changesOnly').textContent='本次修改 · '+changed.length
 $('shots').replaceChildren()
 info.shots.forEach((shot,i)=>{
  const button=btn('',()=>{v.currentTime=(shot.start+.05)/info.fps;v.play()})
  const img=document.createElement('img'),t=document.createElement('small'),title=document.createElement('strong')
  img.src='/shot/'+i;img.alt=shot.name
  t.textContent=fmt(shot.start*1000/info.fps).slice(info.frames/info.fps>=3600?0:3,-4)+'  ·  '+shot.kind
  if(shot.change){button.classList.add('changed');button.title=shot.reviewTimes.join('、')+' · '+shot.change;t.textContent=t.textContent.split('  ·')[0]+' · '+shot.change.replace('原速度的 ','')}
  title.textContent=shot.name;button.append(img,t,title);$('shots').append(button)
 })
 for(const id of ['allShots','foodShots','changesOnly','shotNotes'])$(id).onclick=()=>filterShots(id)
 filterShots('allShots');shotIndex=-1;watch('/picture.mp4',0,Infinity,false);notes();paintShot()
}
$('s4').onclick=()=>{if(stage!==4)show(4)}
$('startMovie').onclick=()=>{if(v.paused)v.play();else v.pause()}
for(const e of ['play','pause','ended'])v.addEventListener(e,()=>{$('startMovie').textContent=v.paused?'▶ 播放':'Ⅱ 暂停'})
function notes(){
 const entries=S.comments.filter(x=>x.version===S.version&&x.phase===4&&x.pictureName===picture?.name)
 $('shotNotes').textContent='镜头意见 · '+entries.length
 $('endNotes').replaceChildren()
 for(const c of entries){
  $('endNotes').append(btn(c.time+'  '+c.shot+' · '+c.text,()=>{const a=c.time.split(':').map(Number);v.currentTime=a[0]*3600+a[1]*60+a[2];v.play()}))
 }
 if(!entries.length)$('endNotes').textContent='播放时点击左侧意见框，保存后可在这里按时间回看。'
 for(let el of [$('comments'),$('musicNotes')]){
 el.replaceChildren()
 for(let c of S.comments.filter(x=>x.version===S.version&&x.phase!==4)){
  el.append(btn(c.time+'  '+(c.phase===2?'口播':'配乐')+' · '+c.text,()=>{const a=c.time.split(':').map(Number);v.currentTime=a[0]*3600+a[1]*60+a[2];v.play()}))
 }
 if(!el.children.length)el.textContent='还没有本版意见'
 }
}
function show(i){
 if(locked||(i===4?!picture:i>S.phase))return
 if(stage!==1&&memo.value&&!confirm('尚有未保存的意见，放弃这条意见吗？'))return
 if(stage===1&&i!==1&&dirty()){safe(async()=>{await send('/edit',noteSnapshot());show(i)})();return}
 stage=i;nav();$('repeat').textContent='↺　重听';$('memo').placeholder=i===4?'例如，这个镜头多停一秒，换成酥心近景。':'在这里写修改意见。'
 if(i===1){$('source').dataset.id='';return focusRow(current,false)}
 $('subBox').hidden=true;$('save').textContent='保存意见';$('source').dataset.id='';memo.value='';mark=0;$('label').textContent='在当前时间添加意见';$('memoTip').textContent='点输入框定位';$('variants').replaceChildren()
 if(i===4)return finished()
 $('source').textContent=S.version;$('camera').textContent=i===2?'纯口播 · 30 fps':'配乐试听 · 原声'
 $('quote').textContent=i===2?'核对选句顺序、气口和现场声。':'选曲后可在同一位置对比。'
 $('alt').hidden=true;watch('/rough?v='+S.version,0,Infinity,false)
 $('jump').replaceChildren();let f=0
 S.order.forEach(id=>{const t=f/30;f+=frames(R[id]);$('jump').append(btn(fmt(t*1000)+'  '+id+'　'+subtitle(id),()=>{v.currentTime=t;v.play()}))})
 notes()
 if(i===3){options={...(S.approved||preset)};controls();if(S.approved)audition(false)}
}
function controls(){
 $('tracks').replaceChildren()
 for(const t of [{id:'off',name:'无配乐'},...T]){
  $('tracks').append(btn(t.name+(t.loop?' · 循环':''),()=>{if(!locked){options.track=t.id;controls();audition(true)}},options.track===t.id?'on':''))
 }
 $('levels').replaceChildren();$('options').replaceChildren()
 const meta=S.order.map(i=>R[i])
 const has=k=>meta.some(r=>P[k]?.[r.source]?.some(([a,b])=>b>r.start&&a<r.end))
 for(let [key,name] of Object.entries({voice:'同期人声',bgm:'背景音乐',food:'食物原声',room:'环境原声',duck:'口播压低',lift:'空隙提升',fade:'淡入淡出',protect:'保护食物声'})){
  if((key==='room'&&!has('room'))||(['food','protect'].includes(key)&&!has('food')))continue
  const label=document.createElement('label'),input=document.createElement('input')
  if(typeof options[key]==='boolean'){
   input.type='checkbox';input.checked=options[key];input.onchange=()=>options[key]=input.checked;label.append(input,name);$('options').append(label)
  }else{
   const n=document.createElement('span');input.type='range';input.value=options[key];n.textContent=input.value+'%'
   input.oninput=()=>{options[key]=+input.value;n.textContent=input.value+'%'};label.append(name,input,n);$('levels').append(label)
  }
 }
 $('solo').disabled=options.track==='off'
 $('about').textContent='只显示已标注的声轨。同期声按时段拆分，重叠的声音保留在原录音里。'
 $('approved').replaceChildren()
 if(S.approved){
  const a=document.createElement('a');a.href='/final';a.download='带配乐口播.mp4';a.textContent='下载已确认的带配乐口播 ↓'
  $('approved').append('已保存到 '+S.export+'　',a)
 }
}
const audition=safe(async(play,exporting=false)=>{
 if(locked)return
 let at=v.currentTime;v.pause();original()
 await send(exporting?'/export':'/mix',{mix:{...options}})
 if(exporting){controls();say('已保存口播混音、分轨与时码表。完整预剪单独审片。');watch('/final?r='+S.rev,at,Infinity,false);$('camera').textContent='已确认 · '+(T.find(t=>t.id===S.approved.track)?.name||'无配乐');return}
 watch('/listen?r='+S.rev,at,Infinity,false)
 $('camera').textContent='随画试听 · '+(T.find(t=>t.id===S.mix.track)?.name||'无配乐')
 if(play)await v.play()
})
$('solo').onclick=safe(async()=>{if(locked)return;v.pause();original();audio.src='/track/'+options.track;audio.currentTime=v.currentTime;await audio.play();$('camera').textContent='只听音乐 · 点原声对比停止'})
$('original').onclick=()=>{watch('/rough?v='+S.version,v.currentTime,Infinity,true);$('camera').textContent='原声'}
$('back').onclick=()=>{if(!locked){options={...(S.approved||preset)};controls();audition(true)}}
$('preview').onclick=()=>audition(true)
$('export').onclick=()=>audition(false,true)
$('import').onclick=()=>$('file').click()
$('file').onchange=safe(async e=>{const file=e.target.files[0];if(!file)return;e.target.value='';await send('/import',{},file);controls();say('已导入，请点曲名试听')})
$('save').onclick=safe(async()=>{
 if(stage===1){await send('/edit',noteSnapshot());draw();captions()}
 else if(memo.value.trim()){await send('/note',{ms:mark,stage,pictureName:picture?.name,text:memo.value.trim()});notes();memo.value=''}
 say('已保存到本机')
})
memo.onfocus=()=>{if(stage!==1&&!memo.value){v.pause();audio.pause();mark=Math.round(v.currentTime*1000);$('memoTip').textContent=fmt(mark)}}
$('go').onclick=safe(async()=>{
 if(S.phase===1){
  if(!confirm('确认当前顺序，开始生成纯口播？这一步生成原声预览，配乐和辅助镜头可后续添加。'))return
  await send('/edit',noteSnapshot());v.pause();await send('/assemble')
 }
 show(2)
})
$('approve').onclick=safe(async()=>{
 if(memo.value.trim())return say('请先保存意见')
 if(S.phase===2){if(!confirm('确认纯口播内容与节奏，进入配乐试听？'))return;v.pause();await send('/approve')}
 show(3)
})
$('revisit').onclick=()=>show(1)
$('repeat').onclick=()=>{if(stage===1)focusRow(current,true,cam);else{v.currentTime=0;v.play()}}
$('alt').onclick=()=>focusRow(current,true,!cam)
$('all').onclick=()=>tab(true);$('selected').onclick=()=>tab(false)
$('search').oninput=draw;$('kind').onchange=draw
$('undo').onclick=safe(async()=>{
 if(locked||!historyEdits.length)return
 if(S.phase>1&&!confirm('撤销将返回之前的选句，已有文件保留。继续吗？'))return
 const old=historyEdits.at(-1);await send('/edit',{...old,notes:noteSnapshot().notes,captionEdits:snapCaptions()});historyEdits.pop();focusRow(S.order[0]||current,false);tab(!S.order.length)
})
for(let b of $('modes').querySelectorAll('button:not(#undo)'))b.onclick=safe(async()=>{
 const name=b.textContent;if(locked||name===S.mode)return
 let order=P.orders[name]||S.order
 if(S.mode==='自由编排'&&P.orders[name]&&!confirm('切换到建议顺序？可点撤销返回。'))return
 await change(order,name,order[0]||current);tab(name==='自由编排')
})
for(let i=1;i<=3;i++)$('s'+i).onclick=()=>{if(i!==stage)show(i)}
$('srt').onclick=safe(async e=>{
 if(!dirty())return
 e.preventDefault();await send('/edit',noteSnapshot());draw();$('srt').click()
})
$('handoff').onclick=()=>{if(!locked)$('exchangeDialog').showModal()}
$('closeOut').onclick=()=>$('exchangeDialog').close()
for(const [id,path] of [['xmlOut','/timeline'],['clipOut','/clips']]){
 $(id).onclick=async()=>{
  if(locked)return
  const msg=$('exchangeResult')
  $('xmlOut').disabled=$('clipOut').disabled=true
  msg.textContent='正在导出，请保持本机程序运行…'
  try{
   if(dirty())await send('/edit',noteSnapshot())
   msg.textContent=await send(path)
  }catch(e){msg.textContent=e.message}
  finally{$('xmlOut').disabled=$('clipOut').disabled=false}
 }
}
window.addEventListener('beforeunload',e=>{if(S&&((stage===1?dirty():memo.value)||generalText.value!==(editingGeneral?.text||''))){e.preventDefault();e.returnValue=''}})
safe(async()=>{
 let d=await req('/data')
 if(d.job.busy){$('status').textContent=d.job.message;setTimeout(()=>location.reload(),1500);return}
 C=d.captions||d.project.captions||{};P=d.project;S=d.state;T=d.tracks;picture=d.picture;R=Object.fromEntries(P.rows.map(r=>[r.id,r]));current=S.order[0]||P.rows[0].id
 $('title').textContent=P.title;document.title=P.title+' · 口播剪辑 1.1'
 if(Number.isInteger(P.reviewPort)){
  $('previous').hidden=false;$('previous').href='http://127.0.0.1:'+P.reviewPort+'/';$('previous').textContent=P.reviewLabel+' ↗'
 }
 for(const k of new Set(P.rows.map(r=>r.kind)))$('kind').add(new Option(k,k))
 $('status').textContent=Object.keys(C).length?'原声保留 · 普通话字幕':'普通话字幕待补';show(picture&&!picture.changed?4:S.phase);tick()
})()
