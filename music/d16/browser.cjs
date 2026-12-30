const {chromium}=require('playwright'),path=require('node:path'),assert=require('node:assert/strict'),fs=require('node:fs'),{pathToFileURL}=require('node:url');
const root=path.join(__dirname,'../../../outputs/D16');const sealed=fs.existsSync(path.join(root,'delivery-lock.json'));
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
 args:['--disable-gpu','--disable-background-networking','--disable-sync','--mute-audio','--no-first-run']});
 try{
 const context=await browser.newContext({offline:true,viewport:{width:1440,height:900}}),page=await context.newPage(),errors=[],external=[];
 page.setDefaultTimeout(4500);page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(!r.url().startsWith('file:'))external.push(r.url())});
 await page.addInitScript(()=>{window.logs=[];let orig=AudioBufferSourceNode.prototype.start;
 AudioBufferSourceNode.prototype.start=function(at,offset=0){if(this.context instanceof AudioContext)window.logs.push([at,offset,this.buffer.duration,this.playbackRate.value]);return orig.apply(this,arguments)}});
 await page.goto(pathToFileURL(path.join(root,'试听工程/节奏量化试听.html')).href);
 const get=fn=>page.evaluate(fn),btn=k=>page.locator('#'+k).click(),shot=name=>sealed?null:page.screenshot({path:path.join(root,name+'.png'),fullPage:true});
 const pcm=JSON.parse(fs.readFileSync(path.join(root,'pcm.json'),'utf8'));
 await shot('首页');
 const rows=[];
 for(let i=0;i<6;i++){
   await page.locator('#songs button').nth(i).click();await btn('A');await btn('back');await btn('play');
   await page.waitForFunction(()=>run&&pos>.07);
   let test=await get(async()=>{
     let z=window.logs.splice(0),points=['A','Q'].flatMap(k=>t.points.map(p=>2+p[k]/1000));
     let left=trackBuffer.getChannelData(0),right=trackBuffer.getChannelData(1),raw=new Int16Array(left.length*2);
     for(let i=0;i<left.length;i++){raw[i*2]=left[i]*32768;raw[i*2+1]=right[i]*32768}
     const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw.buffer))).map(x=>x.toString(16).padStart(2,'0')).join('');
     return {id:t.id,n:t.n,moved:t.moved,anchor,gen:generation,duration:z[0][2],hash,starts:z.length-1,
       error_ms:Math.max(...points.map((u,j)=>Math.abs(z[j+1][0]-z[0][0]-u)*1000)),offset:z[0][1],
       ok:ga.gain.value>0&&gq.gain.value===0&&$('project').href.endsWith(t.id+'-A/')&&gm.gain.value>0}
   });
   assert.ok(test.ok&&test.n*2===test.starts&&test.duration===16&&test.offset===0&&test.error_ms<1e-6&&test.hash===pcm[test.id],JSON.stringify(test));
   await btn('Q');await page.keyboard.press('1');assert.ok(await get(()=>run&&arm==='A'&&ga.gain.value>0&&gq.gain.value===0));
   await page.keyboard.press('2');assert.ok(await get(()=>run&&arm==='Q'&&ga.gain.value===0&&gq.gain.value>0&&$('project').href.endsWith(t.id+'-Q/')&&!window.logs.length));
   assert.deepEqual(await get(()=>[anchor,generation]),[test.anchor,test.gen]);
   if(i===0){
     await btn('songOn');assert.ok(await get(()=>gm.gain.value===0&&gq.gain.value>0));await btn('songOn');
     await btn('clickOn');assert.ok(await get(()=>gm.gain.value>0&&!ga.gain.value&&!gq.gain.value));await btn('clickOn');
     await btn('overlay');assert.ok(await get(()=>!overlay));await btn('overlay');
   }
   await page.selectOption('#speed','.5');
   assert.ok(await get(()=>{
     let z=window.logs.splice(0),ts=['A','Q'].flatMap(k=>t.points.map(p=>2+p[k]/1000).filter(x=>x>=offset-1e-8));
     return z.length===ts.length+1&&z[0][3]===.5&&z[0][1]===offset&&ts.every((u,j)=>Math.abs(z[j+1][0]-anchor-2*(u-offset))<1e-7)
   }));
   await btn('next');await page.waitForFunction(()=>run&&pos>1.3&&hitboxes.length>0);
   let before=await get(()=>[pos,hitboxes[0].y,hitboxes[0].j]);await page.waitForTimeout(95);
   assert.ok(await page.evaluate(([p,y,j])=>pos>p&&Math.abs(pos-now())<.1&&(!hitboxes.find(h=>h.j===j)||hitboxes.find(h=>h.j===j).y>y),before));
   await btn('play');await page.selectOption('#speed','1');await get(()=>window.logs.splice(0));
   test.render_max_samples=await get(async()=>{
     // Render only the two click buses. A and Q occupy separate channels.
     const off=new OfflineAudioContext(2,16*44100,44100),join=off.createChannelMerger(2);
     join.connect(off.destination);
     let buses=[off.createGain(),off.createGain()];
     buses.forEach((b,i)=>b.connect(join,0,i));
     let buf=off.createBuffer(1,Math.ceil(.022*44100),44100),x=buf.getChannelData(0);
     for(let i=0;i<x.length;i++){let s=i/44100;x[i]=.66*Math.sin(2*Math.PI*1710*s)*Math.exp(-s*240)}
     for(let j=0;j<2;j++)for(let p of t.points){
        let src=off.createBufferSource();src.buffer=buf;src.connect(buses[j]);src.start(2+p['AQ'[j]]/1000)
     }
     const rendered=await off.startRendering();
     let worst=0;
     for(let j=0;j<2;j++){
       const out=rendered.getChannelData(j),hits=[];
       for(let k=0;k<out.length;k++){if(Math.abs(out[k])>.05){hits.push(k-1);k+=Math.ceil(.023*44100)}}
       if(hits.length!==t.n)return -1;
       hits.forEach((k,n)=>{worst=Math.max(worst,Math.abs(k-(2+t.points[n]['AQ'[j]]/1000)*44100))})
     }
     return worst
   });
   assert.ok(test.render_max_samples>=0&&test.render_max_samples<1);
   assert.ok(fs.existsSync(path.join(root,'试听工程','charts','D16-'+test.id+'-Q','maidata.txt')));
   delete test.gen;delete test.anchor;rows.push(test)
 }
 assert.equal(rows.reduce((n,r)=>n+r.n,0),684);
 await btn('loop');await get(()=>seek(15.85,true));await page.waitForFunction(()=>pos<1&&run&&offset===0);await btn('play');await btn('loop');
 await page.locator('#wave').click({position:{x:350,y:10}});assert.ok(await get(()=>pos>3.5&&pos<4.6&&!run));
 await btn('next');await shot('试听页');
 await page.keyboard.press('ArrowRight');assert.ok(await get(()=>focus>=0&&!run&&Math.abs(2+t.points[focus][arm]/1000-pos)<1e-7));
 await btn('help');assert.ok(await get(()=>$('guide').open));await btn('close');
 for(let [width,height] of [[1366,768],[1280,700],[1024,720],[990,700],[390,820]]){
   await page.setViewportSize({width,height});await page.waitForTimeout(110);
   assert.ok(await get(()=>document.body.scrollWidth<=innerWidth+1&&$('lanes').clientHeight>210&&$('next').getBoundingClientRect().bottom<=$('next').parentElement.getBoundingClientRect().bottom));
   if(width===390)await shot('窄屏')
 }
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 let result={browser:browser.version(),headless:true,muted:true,rows,loop:true,speed:.5,switch:true,mute:true,seek:true,errors,external};
 const f=path.join(root,'browser.json');if(!fs.existsSync(path.join(root,'delivery-lock.json')))fs.writeFileSync(f,JSON.stringify(result,null,2));
 console.log('Passed',rows.length,rows.reduce((n,r)=>n+r.starts,0),errors,external)
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})


