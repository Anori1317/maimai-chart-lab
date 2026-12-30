const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url');
const root=path.join(__dirname,'../../../outputs/D12');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
 args:['--disable-gpu','--disable-background-networking','--disable-sync','--mute-audio','--no-first-run']});
 try{
 const ctx=await browser.newContext({offline:true,viewport:{width:1400,height:1040}}),page=await ctx.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.join(root,'起音复听.html')).href);
 const get=fn=>page.evaluate(fn),btn=k=>page.locator('#'+k).click({timeout:4000});
 await page.waitForSelector('#unheard',{timeout:5000});
 assert.equal(await get(()=>Object.keys(notes).length),0);
 assert.equal(await get(()=>tracks.reduce((a,v)=>a+v.points.length,0)),1263);
 await btn('unheard');await page.waitForFunction(()=>run&&ctx.state==='running');
 const a=await get(()=>[anchor,clip,start,voices.length,focusPoint().src.length]);
 assert.equal(a[4],1);assert.ok(Math.abs(a[1][1]-a[1][0]-1.2)<.00001);
 await page.waitForFunction(st=>start>st,a[2],{timeout:3500});
 await btn('echo');await btn('compare');
 assert.equal(await get(()=>voices.length),a[3]-1);
 await btn('unsure');assert.equal(await get(()=>voices.length),a[3]);
 await btn('next');assert.ok(await get(()=>anchor)!==a[0]);
 await btn('attack');await btn('focusPlay');
 assert.equal(await get(()=>clip),null);assert.ok(!(await get(()=>run)));
 await page.evaluate(()=>seek(2.15,false));
 await btn('missing');assert.equal(await get(()=>Object.values(notes).filter(x=>x==='missing').length),1);
 let saved=await get(()=>packageNotes());assert.equal(JSON.parse(saved).rows.length,3);
 await btn('undo');assert.equal(await get(()=>Object.keys(notes).length),2);
 await page.evaluate(text=>importNotes(text),saved);
 assert.equal(await get(()=>Object.keys(notes).length),3);
 assert.ok(await get(()=>{try{importNotes('{"marks":{}}');return false}catch{return true}}));
 await page.reload();await page.waitForSelector('#reviewCount');
 assert.equal(await get(()=>Object.keys(notes).length),3);
 assert.equal(await get(()=>reviewed),false);
 for(let j=0;j<11;j++){
  await btn('candidate');
  assert.ok(await get(()=>anchor===cases[caseNo].sec&&t.id===cases[caseNo].id&&!!clip));
  const n=await get(()=>voices.length);
  await btn('ignore');assert.equal(await get(()=>voices.length),n-1);
  await btn('ignore');assert.equal(await get(()=>voices.length),n);
 }
 await btn('focusPlay');
 await page.screenshot({path:path.join(root,'复听页.png'),fullPage:true});
 await page.setViewportSize({width:390,height:820});
 assert.ok(await get(()=>document.body.scrollWidth<=innerWidth+1));
 for(let i=0;i<10;i++){
   await page.locator('#list button').nth(i).click();
   assert.equal(await get(()=>clip),null);
   assert.ok(await get(()=>document.querySelector('#folder').href.includes('/D10/')));
 }
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({localLoop:true,marking:true,restore:true,mobile:true,errors}))
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
