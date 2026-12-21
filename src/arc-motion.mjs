// A search over possible actions, not a simulator of the game's sensors.
// Circular slide notation: https://w.atwiki.jp/simai/pages/23.html
const EPS=1e-7
const SECTOR=Math.PI/4
const hands=['L','R']
const other=h=>h==='L'?'R':'L'
const riskSide=(hand,x)=>(hand==='L'?x:-x)>EPS
const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1])
const parameters={wrongSide:0.8,swap:0.5,resume:0.2,lead:0.1,beam:512}

function position(key) {
  if(key==='C') return [0,0]
  const angle=(Number(key.at(-1))-('DE'.includes(key[0])?1:0.5))*SECTOR
  const r=key[0]==='B'?0.48:key[0]==='E'?0.76:1
  return [r*Math.sin(angle),-r*Math.cos(angle)]
}

// < and > refer to left/right as seen from the starting half of the dial.
// An explicit return to the origin is a full turn, not zero movement.
function ring(branch) {
  const a=Number(branch.from),b=Number(branch.to)
  const cw=(b-a+8)%8
  const shape=branch.shape
  if(branch.legs.length!==1 || !['<','>','^'].includes(shape)) return
  if(shape==='^' && ![2,3,5,6].includes(cw)) return
  const upper=a<=2 || a>=7
  const sign=shape==='^'?(cw<4?1:-1):((shape==='>')===upper?1:-1)
  const n=(sign===1?cw:(8-cw)%8)||8
  return Array.from({length:n+1},(_,i)=>String((a-1+sign*i+8)%8+1))
}

const travel=(d,t)=>d<EPS?0:t>EPS?d*d/t:Infinity
const stateId=(hand,last)=>hand+'@'+last.key+'@'+last.release
function press(p,hand,key,id,sec,role,grid=null) {
  const prev=p[hand],center=position(key)
  const gap=prev?sec-prev.release:null
  if(prev && gap<=EPS) return
  const d=prev?distance(prev.center,center):0
  const cross=riskSide(hand,center[0])
  const risks=cross?['跨侧']:[]
  const cost=travel(d,gap)+(cross?parameters.wrongSide:0)
  if(d>0.6 && gap<0.12) risks.push('快速回手')
  const step={grid,role,keys:[key],ids:[id],center,sec,release:sec,hand,gap,distance:d,cross,risks}
  return {...p,[hand]:{center,key,release:sec},score:p.score+cost,steps:[...p.steps,step],
    order:role==='touch'?p.order+hand:p.order}
}

function advance(p,branch,arc,index,at,nominal,hand,period) {
  const last=p.progress.at(-1)
  const prev=p[hand],from=last.key,key=arc[index]
  const center=position(key),begin=position(from)
  if(at<=last.sec+EPS || (prev && at<=prev.release+EPS)) return
  const d=prev?distance(prev.center,begin):0
  // Minimize d^2/approachTime + sector^2/sweepTime. A new hand can
  // approach in parallel, but cannot move the cursor before it arrives.
  const free=prev?.release??last.sec
  const start=Math.max(last.sec,free+(at-free)*d/(d+SECTOR))
  const duration=at-start
  if(duration<=EPS) return
  const resumed=prev && prev.release>last.sec+EPS
  const phase=last.hand!==hand?'handoff':resumed?'resume':'sweep'
  const lead=Math.max(0,nominal-at)
  const cross=riskSide(hand,center[0])
  const risks=cross?['跨侧']:[]
  if(phase==='handoff') risks.push('换手接轨')
  if(phase==='resume') risks.push('触摸后回轨')
  if(lead>EPS) risks.push('提前扫过')
  if(duration<0.12) risks.push('快速扫弧')
  const cost=travel(d,start-free)+travel(SECTOR,duration)
    + (cross?parameters.wrongSide:0)+parameters.lead*(lead/period)**2
    + (phase==='handoff'?parameters.swap:phase==='resume'?parameters.resume:0)
  if(!Number.isFinite(cost)) return
  const step={grid:null,role:'sweep',keys:[from+'→'+key],ids:[branch.id],center,
    sec:start,release:at,hand,gap:prev?start-free:null,distance:d,arcDistance:SECTOR,cross,risks}
  const point={index,from,key,start,sec:at,nominal,lead,hand,phase}
  return {...p,[hand]:{center,key,release:at},score:p.score+cost,
    steps:[...p.steps,step],progress:[...p.progress,point]}
}

// All contacts on the way to a candidate checkpoint are assigned first.
// If a hand takes one, its next sweep must approach the previous checkpoint
// after that contact. This also forbids a touch and a tail on the same hand.
function contacts(paths,events,until,mask,limit) {
  for(const event of events){
    if(event.sec>until+EPS) break
    const next=[]
    for(const p of paths) {
      if(p.order.length>event.index) { next.push(p); continue }
      for(const hand of hands) {
        if(mask[event.index]!=='?' && mask[event.index]!==hand) continue
        const q=press(p,hand,event.key,event.id,event.sec,'touch',event.grid)
        if(q) next.push(q)
      }
    }
    paths=limit(next)
  }
  return paths
}

function initial(head,branch) {
  const starts=[]
  for(const hand of hands){
    let path={score:0,steps:[],progress:[],order:'',head:hand}
    for(const o of head.objects) {
      path=press(path,o.id===branch.headId?hand:other(hand),o.key,o.id,head.sec,'head',head.grid)
    }
    for(const h of hands){
      const same=Math.abs(branch.start-head.sec)<EPS && h===hand
      const q=same?path:press(path,h,branch.from,branch.id,branch.start,'launch')
      if(q) starts.push({...q,launch:h,progress:[{index:0,key:branch.from,from:branch.from,
        start:branch.start,nominal:branch.start,sec:branch.start,lead:0,hand:h,phase:'launch'}]})
    }
  }
  return starts
}

function asOption(p,branch) {
  const {score,head,launch,order,progress}=p
  const final=progress.at(-1),tail=final.hand
  const last={grid:null,role:'tail',keys:[branch.to],ids:[branch.id],center:position(branch.to),
    sec:final.sec,release:final.sec,hand:tail,gap:0,distance:0,cross:false,
    risks:final.lead>EPS?['假设提前收尾，未验证判定']:[]}
  const steps=[...p.steps,last].sort((a,b)=>a.sec-b.sec)
  return {score,head,launch,tail,order,steps,progress}
}

export function planMotion(chart,branch,targets,{order,allowLead=true,earlyTail=false}={}) {
  if(earlyTail&&!allowLead) throw Error('允许提前收尾需要开启提前扫弧')
  const arc=ring(branch)
  if(!arc) return {pending:'仅计算单段圆弧，其他形状或多段路径缺少中间定位。'}
  const head=chart.points.find(p=>p.objects.some(o=>o.id===branch.headId))
  const end=Math.max(branch.end,targets.at(-1)?.sec??branch.end)
  if(chart.branches.some(b=>b.id!==branch.id && b.end>=branch.at-EPS && b.at<=end+EPS) ||
     chart.holds.some(h=>h.at<=end+EPS && h.release>=branch.at-EPS))
    return {pending:'伴随长押或其他轨迹，暂不独立给出扫弧手序。'}
  if(!head || head.objects.length>2 || head.objects.some(o=>o.id!==branch.headId&&o.type!=='tap'))
    return {pending:'星头同格动作超出支持范围。'}
  const moves=chart.points.filter(p=>p.sec>branch.at+EPS && p.sec<=end+EPS)
  if(!moves.length || moves.length!==targets.length ||
    moves.some((p,i)=>p.grid!==targets[i].grid || p.sec<branch.start-EPS ||
      p.objects.length!==1 || p.objects[0].type!=='touch'))
    return {pending:'须覆盖起星后全部动作，目前只支持启动后的单触摸。'}
  const mask=order??'?'.repeat(moves.length)
  if(typeof mask!=='string' || mask.length!==moves.length || /[^LR?]/.test(mask))
    throw Error('按触摸顺序填写等长的 L、R 或 ?')
  const events=moves.map((p,index)=>({index,grid:p.grid,sec:p.sec,key:p.objects[0].key,id:p.objects[0].id}))
  const period=branch.move/(arc.length-1)
  const bounded=mask.split('?').length-1>8
  let exact=true
  function limit(paths) {
    if(!bounded || paths.length<=parameters.beam) return paths
    exact=false
    return paths.sort((a,b)=>a.score-b.score).slice(0,parameters.beam)
  }
  let paths=initial(head,branch)
  for(let index=1;index<arc.length;index++) {
    const tail=index===arc.length-1
    const nominal=tail?branch.end:branch.start+index*period
    const next=[]
    for(const lead of (tail&&!earlyTail)||!allowLead?[0]:[0,0.5,1]){
      const at=nominal-lead*period
      const ready=paths.filter(p=>p.progress.at(-1).sec<at-EPS)
      const best=new Map()
      for(const p of contacts(ready,events,at,mask,limit)){
        for(const hand of hands) {
          const q=advance(p,branch,arc,index,at,nominal,hand,period)
          if(!q) continue
          // Current hand/key/time are fixed. The other hand's latest
          // position/release plus the observed prefix determine future cost.
          const o=q[other(hand)]
          const id=q.order+':'+(o?stateId(hand,o):hand)
          if(!best.has(id)||q.score<best.get(id).score) best.set(id,q)
        }
      }
      next.push(...best.values())
    }
    paths=limit(next)
  }
  const finals=contacts(paths,events,end,mask,limit).sort((a,b)=>a.score-b.score)
  const best=new Map()
  for(const p of finals) if(!best.has(p.order)) best.set(p.order,p)
  if(!best.size) return {exact,pending:exact?'在当前时间与分手约束下无可用路径。':'搜索截断后未找到可用路径。'}
  return {options:[...best.values()].slice(0,3).map(p=>asOption(p,branch)),
    exact,ranking:[...best.keys()],arc,period,allowLead,earlyTail,parameters:{...parameters},
    pending:'按圆周等角分段，'+(earlyTail?'对照实验允许尾点提前。':'起尾固定。')+(allowLead?'途中可提前半段或一段，':'只取标称时间，')+
      '允许回轨和换手。按位移平方除以用时及附加代价排序。仅为离散运动假设，未验证机台判定。'}
}
