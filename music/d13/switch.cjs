const {chromium}=require('playwright'),path=require('node:path'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url');
const root=path.join(__dirname,'../../../outputs/D13');
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
 args:['--disable-gpu','--disable-background-networking','--disable-sync','--mute-audio','--no-first-run']});
 try{
 const ctx=await browser.newContext({offline:true,viewport:{width:1390,height:930}}),page=await ctx.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.records=[];let fn=AudioBufferSourceNode.prototype.start;
 AudioBufferSourceNode.prototype.start=function(...arg){window.records.push(arg[0]);return fn.apply(this,arg)}});
 await page.goto(pathToFileURL(path.join(root,'对照工程/时间对照.html')).href);
 const get=fn=>page.evaluate(fn),btn=k=>page.locator('#'+k).click({timeout:3000});
 let n=0,moves=0;
 for(let i=0;i<10;i++){
   await page.locator('#list button').nth(i).click();
   await btn('A');await btn('play');await page.waitForFunction(()=>run&&pos>0);
   assert.ok(await get(()=>clicks.gain.value>0&&second.gain.value===0&&$('path').value===tracks[cur].path));
   let result=await get(()=>{
    let r=window.records.splice(0),a=tracks[cur],events=a.points.concat(a.shifted);
    return [start,a.points.length,a.moved,r.length===events.length+1&&events.every((p,j)=>Math.abs(r[j+1]-r[0]-p.sec)<1e-7)]});
   n+=result[1];moves+=result[2];assert.ok(result[3]);
   await btn('T');
   assert.equal(await get(()=>start),result[0]);
   assert.ok(await get(()=>second.gain.value>0&&clicks.gain.value===0&&t.points===tracks[cur].shifted&&$('path').value===tracks[cur].newPath));
   await page.keyboard.press('1');assert.ok(await get(()=>!alt&&run));
   await page.keyboard.press('2');assert.ok(await get(()=>alt&&run&&window.records.length===0));
   await btn('play')
 }
 assert.equal(n,1263);assert.equal(moves,873);assert.deepEqual(errors,[]);
 await page.evaluate(()=>seek(4.72,false));await page.screenshot({path:path.join(root,'对照页.png'),fullPage:true});
 await page.setViewportSize({width:390,height:820});assert.ok(await get(()=>document.body.scrollWidth<=innerWidth+1));
 console.log(JSON.stringify({n,moves,errors,ok:true}))
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
