// All decisions belong to the local listener. No inferred labels or source edits.
const STORAGE='maimai-D12-__SIGNATURE__',codes=['attack','echo','unsure','missing'],names=['有新起音','仅延续或尾响','听不准','可能漏检'];
const cases=__CASES__;
let notes={},historyLog=[],clip=null,reviewed=false,anchor=null,caseNo=-1,omit=null;
function signature(p){return t.id+'@'+Math.round(p.sec*100)}
function keyAt(time){return t.id+'@'+Math.round(time*100)}
function validate(r){
 if(!r||typeof r!=='object'||Array.isArray(r)||Object.keys(r).length>15000)throw Error('格式不符');
 for(let [k,v] of Object.entries(r)){
  if(!/^\d{6}@\d{3,4}$/.test(k)||!codes.includes(v))throw Error('标记不合法');
  let [sid,fr]=k.split('@'),song=tracks.find(x=>x.id===sid),time=Number(fr);
  if(!song||time<200||time>=1400)throw Error('超出打点区间');
  let distance=Math.min(...song.points.map(q=>Math.abs(time-q.frame-200)));
  if(v==='missing'?distance<=2:distance!==0)throw Error('标记与 D10 位置不匹配')
 }
 return r
}
function persist(){
 try{localStorage.setItem(STORAGE,JSON.stringify(notes));$('status').textContent=''}
 catch{$('status').textContent='本机未允许保存，关闭前请导出标记。'}
}
function restore(){
 try{notes=validate(JSON.parse(localStorage.getItem(STORAGE)||'{}'))}
 catch{$('status').textContent='未能恢复本地标记。可从导出文件导入。'}
}
function focusPoint(){
 if(anchor!==null)return t.points.find(p=>p.sec===anchor)??nearest(pos);
 return nearest(pos)
}
function reviewPoints(){
 if(!reviewed)return t.points.filter(p=>signature(p)!==omit);
 let points=t.points.filter(p=>notes[signature(p)]!=='echo');
 for(let [k,mark] of Object.entries(notes))if(k.startsWith(t.id+'@')&&mark==='missing')points.push({sec:+k.split('@')[1]/100});
 return points.filter(p=>signature(p)!==omit).sort((a,b)=>a.sec-b.sec)
}
function refreshNotes(){
 let p=focusPoint(),sel=notes[signature(p)],total=Object.keys(notes).length;
 let local=Object.entries(notes).filter(([k,v])=>k.startsWith(t.id+'@'));
 let miss=local.filter(([k,v])=>v==='missing').length;
 $('reviewCount').textContent='本曲 '+(local.length-miss)+' / '+t.points.length+' 已听　·　疑漏 '+miss+'　·　共 '+total+' 条';
 $('focusName').textContent='目标 '+p.sec.toFixed(2)+' s　'+(sel?names[codes.indexOf(sel)]:'未标记');
 let number=cases.findIndex(q=>q.id===t.id&&q.sec===p.sec);
 $('caseName').textContent=number<0?'跨曲浏览 11 处收尾疑点，未判定正误':('争议点 '+(number+1)+' / '+cases.length+'　原曲 '+p.original.toFixed(2)+' s　'+({D:'鼓轨',M:'混音',DM:'鼓轨＋混音'})[p.src]);
 $('ignore').disabled=!clip;
 $('ignore').textContent=omit?'恢复目标点击':'仅静音目标';
 $('ignore').classList.toggle('active',!!omit);
 for(let code of codes.slice(0,3))$(code).classList.toggle('active',sel===code);
 $('undo').disabled=!historyLog.length;
 $('compare').textContent=reviewed?'复听层 · 已改点击':'原始点击';
 $('compare').classList.toggle('active',reviewed);
 $('focusPlay').textContent=clip?'停止局部循环':'循环此点 ±0.6 s';
 $('focusPlay').classList.toggle('active',!!clip)
}
function boundaries(){
 if(!clip)return [0,16];
 return clip
}
function leaveClip(){
 if(!clip)return;
 stop();clip=null;anchor=null;omit=null;render()
}
function localPlay(at){
 stop();omit=null;anchor=at;clip=[Math.max(0,at-.6),Math.min(16,at+.6)];pos=clip[0];schedule()
}
function saveNote(k,mark){
 let next={...notes};
 if(next[k]===mark)delete next[k];else next[k]=mark;
 if(mark==='missing'&&next[k]){
   const [id,f]=k.split('@');
   if(Object.keys(next).some(u=>u!==k&&u.startsWith(id+'@')&&Math.abs(+u.split('@')[1]-Number(f))<=2))throw Error('20 毫秒内已有标记')
 }
 validate(next);historyLog.push(notes);if(historyLog.length>100)historyLog.shift();
 notes=next;persist();if(reviewed&&run)seek(pos,true);else render()
}
function marker(q){let v=notes[signature(q)];return v==='attack'?'✓':v==='echo'?'×':v==='unsure'?'?':''}
function paintNotes(a,X,h){
 for(const p of t.points){
   let mark=marker(p);if(!mark)continue;
   a.textAlign='center';a.fillStyle='#f7f9ff';a.font='13px sans-serif';a.fillText(mark,X(p.sec),28)
 }
 for(const [k,v] of Object.entries(notes))if(v==='missing'&&k.startsWith(t.id+'@')){
   let x=X(+k.split('@')[1]/100);a.fillStyle='#fe84b1';a.fillRect(x-1,31,2,h-100);a.fillText('+',x,26)
 }
 if(clip){a.strokeStyle='#d2ddff';a.strokeRect(X(clip[0]),1,X(clip[1])-X(clip[0]),h-2)}
}
function packageNotes(){return JSON.stringify({version:STORAGE,marks:notes,rows:Object.entries(notes).map(([k,value])=>{
 let [id,f]=k.split('@'),s=tracks.find(q=>q.id===id),p=s.points.find(z=>z.frame+200===+f);
 return {id,clip_ms:+f*10,original_ms:(s.start-2)*1000+f*10,mark:value,source:p?.src??''}
})},null,2)}
function importNotes(text){
 const data=JSON.parse(text);if(data.version!==STORAGE)throw Error('不是同一批试听工程');
 const saved=validate(data.marks);
 let next={...notes};
 for(const [k,v] of Object.entries(saved)){
  if(k in next&&next[k]!==v)throw Error('标记冲突，未更改当前记录');
  if(v==='missing'&&Object.keys(next).some(u=>u!==k&&u.slice(0,7)===k.slice(0,7)&&Math.abs(+u.slice(7)-(+k.slice(7)))<=2))throw Error('漏点太近，未合并');
  next[k]=v
 }
 historyLog.push(notes);notes=next;persist();if(reviewed&&run)seek(pos,true);else render()
}
function attach(){
 restore();
 $('candidate').onclick=()=>{
  caseNo=(caseNo+1)%cases.length;let q=cases[caseNo];
  select(tracks.findIndex(s=>s.id===q.id));reviewed=false;localPlay(q.sec)
 };
 $('ignore').onclick=()=>{
  if(!clip)return;
  omit=omit?null:signature(focusPoint());seek(clip[0],true)
 };
 for(let code of codes.slice(0,3))$(code).onclick=()=>{
  if(!clip&&run)stop();
  if(!clip&&(pos<2||pos>=14)){$('status').textContent='请先定位到中间 12 秒的落点。';return}
  saveNote(signature(focusPoint()),code)
 };
 $('missing').onclick=()=>{
  if(clip)leaveClip();else if(run)stop();
  try{saveNote(keyAt(pos),'missing')}catch{$('status').textContent='请在打点区间内选择离现有点超过 20 毫秒的位置。'}
 };
 $('undo').onclick=()=>{if(historyLog.length){notes=historyLog.pop();persist();if(reviewed&&run)seek(pos,true);else render()}};
 $('compare').onclick=()=>{reviewed=!reviewed;if(run)seek(pos,true);else render()};
 $('focusPlay').onclick=()=>{if(clip){let goal=anchor;leaveClip();seek(goal,false)}else localPlay(focusPoint().sec)};
 $('unheard').onclick=()=>{
  let selected=focusPoint().sec;
  let options=t.points.filter(p=>p.src.length===1&&!notes[signature(p)]);
  if(!options.length){$('status').textContent='本曲单源候选已全部复听。';return}
  let p=options.find(p=>p.sec>(pos<2&&!clip?0:selected)+.001)??options[0];localPlay(p.sec)
 };
 $('export').onclick=()=>{
  let file=new Blob([packageNotes()],{type:'application/json;charset=utf-8'}),link=document.createElement('a');
  link.href=URL.createObjectURL(file);link.download='D12-复听记录.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000)
 };
 $('load').onchange=async e=>{
  try{let f=e.target.files[0];if(!f)return;if(f.size>4000000)throw Error('文件过大');
  importNotes(await f.text())}catch(err){$('status').textContent='导入失败 · '+err.message}finally{e.target.value=''}
 };
 $('loadButton').onclick=()=>$('load').click()
}
