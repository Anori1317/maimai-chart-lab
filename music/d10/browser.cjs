const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url'),assert=require('node:assert/strict');
const root=path.join(__dirname,'../../../outputs/D10'),entry=path.join(root,'试听工程/起音试听.html');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
 args:['--disable-gpu','--disable-background-networking','--disable-sync','--mute-audio','--no-first-run']});
 try{
 const ctx=await browser.newContext({offline:true,viewport:{width:1380,height:870}}),page=await ctx.newPage(),errors=[];
 page.on('pageerror',err=>errors.push(err.message));
 await page.addInitScript(()=>{window.scheduled=[];const play=AudioBufferSourceNode.prototype.start;
   AudioBufferSourceNode.prototype.start=function(...args){window.scheduled.push(args[0]);return play.apply(this,args)}});
 await page.goto(pathToFileURL(entry).href);await page.waitForSelector('#list button');
 const get=code=>page.evaluate(code);
 let warm=await get(()=>[tracks.length,document.title]);
 assert.equal(warm[0],10);
 await page.screenshot({path:path.join(root,'试听页.png')});
 let total=0;
 for(let i=0;i<warm[0];i++){
  await page.locator('#list button').nth(i).click();
  await page.locator('#play').click();
  await page.waitForFunction(()=>run&&ctx.state==='running'&&pos>.02);
  let q=await get(()=>[t.id,audio.duration,t.points.length,voices.length,clicks.gain.value,music.gain.value,t.points.map(x=>x.sec)]);
  assert.equal(q[1],16);assert.equal(q[2]+1,q[3]);assert.ok(q[4]>0&&q[5]>0);
  assert.deepEqual(q[6],JSON.parse(fs.readFileSync(path.join(root,'evidence',q[0]+'.json'))).points.map(v=>v.sec));
  let times=await get(()=>window.scheduled.splice(0));
  assert.equal(times.length,q[2]+1);
  assert.ok(q[6].every((sec,j)=>Math.abs(times[j+1]-times[0]-sec)<1e-7));
  total+=q[2];await page.locator('#play').click()
 }
 await page.locator('#list button').first().click();await page.locator('#tick').click();await page.locator('#song').click();
 assert.deepEqual(await get(()=>[music.gain.value,clicks.gain.value]),[0,0]);
 await page.locator('#song').click();await page.locator('#tick').click();
 await page.locator('#next').click();assert.ok(await get(()=>pos===t.points[0].sec));
 await page.locator('#uncertain').click();assert.equal(await get(()=>nearest(pos).src.length),1);
 await page.locator('#sustain').click();assert.ok(await get(()=>t.long.some(x=>x.begin===pos)));
 await page.locator('#speed').selectOption('.5');
 await page.locator('#play').click();assert.ok(await get(()=>rate===.5&&voices[0].playbackRate.value===.5));
 await page.locator('#wave').click({position:{x:200,y:30}});
 await page.waitForTimeout(200);assert.ok(await get(()=>run&&pos>2&&pos<12));
 await page.locator('#repeat').click();await page.evaluate(()=>seek(15.93,true));await page.waitForFunction(()=>run&&pos<1);
 await page.locator('#play').click();
 await page.setViewportSize({width:390,height:844});
 await page.screenshot({path:path.join(root,'窄屏.png'),fullPage:true});
 assert.ok(await get(()=>document.body.scrollWidth<=innerWidth+1));
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({total,errors,ok:true}))
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
