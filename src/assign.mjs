// Relative coordinates only. These costs rank alternative readings, not human limits.
const EPS=1e-7
const adjacentRadius=0.57
function position(key) {
  if (key==='C') return [0,0]
  const zone=key.length===1?'A':key[0]
  const angle=(Number(key.at(-1))-('DE'.includes(zone)?1:0.5))*Math.PI/4
  const r={A:1,B:0.48,D:1,E:0.76}[zone]
  return [Math.sin(angle)*r,-Math.cos(angle)*r]
}
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1])
function task(objects,grid,role) {
  const pos=objects.map(o=>position(o.key))
  const center=[0,1].map(i=>pos.reduce((s,p)=>s+p[i],0)/pos.length)
  return {grid,role,keys:objects.map(o=>o.key),ids:objects.map(o=>o.id),
    center,release:objects[0].release??objects[0].at}
}

// At most one two-touch cluster per three-object cell. Two touch points
// still need two actual contacts. Never silently discard the extra point.
function bundles(p,role) {
  const objects=p.objects
  if(objects.length<=2) return objects.map(o=>task([o],p.grid,role))
  if(objects.length!==3) return
  const touch=objects.filter(h=>h.type==='touch')
  const held=objects.find(h=>h.type==='hold')
  if(!held || touch.length!==2 || dist(...touch.map(h=>position(h.key)))>adjacentRadius) return
  return [task([held],p.grid,role),task(touch,p.grid,role)]
}

function extend(path,batch,order) {
  const last={...path.last}, steps=[]
  let score=path.score
  for(const [i,t] of batch.jobs.entries()) {
    const hand=order[i], prev=last[hand]
    if(prev && prev.release>batch.sec+EPS) return
    const gap=prev?Math.max(0,batch.sec-prev.release):null
    const distance=prev?dist(prev.center,t.center):null
    const cross=(hand==='L'?1:-1)*t.center[0]>EPS
    const risks=[]
    if(cross) risks.push('跨侧')
    if(t.keys.length>1) risks.push('单手双触待核')
    if(prev && distance>0.02 && gap<EPS) risks.push('释放即换位')
    else if(prev && distance>0.6 && gap<0.12) risks.push('快速回手')
    // Allow release and re-strike at the same timestamp, but flag displacements.
    const movement=prev?distance/Math.max(0.04,gap):0
    score+=movement+(cross?0.8:0)
    const step={...t,hand,sec:batch.sec,distance,gap,cross,risks}
    steps.push(step)
    last[hand]=step
  }
  if(last.L && last.R && last.L.release>=batch.sec-EPS && last.R.release>=batch.sec-EPS &&
    last.L.center[0]>last.R.center[0]+0.05) {
    score+=2
    steps[0].risks.push('左右位置反转')
  }
  return {score,last,steps:[...path.steps,...steps]}
}

function solve(batches,width=48) {
  let paths=[{last:{},score:0,steps:[]}]
  for(const batch of batches) {
    if(!batch.jobs) return {pending:'同格需要额外接触，无法按当前双手约束展开',grid:batch.grid}
    const next=[]
    for(const p of paths) for(const order of ['LR','RL']) {
      const result=extend(p,batch,order)
      if(result) next.push(result)
    }
    if(!next.length) return {pending:'候选均与尚未释放的长押冲突，需复核',grid:batch.grid}
    paths=next.sort((a,b)=>a.score-b.score).slice(0,width)
  }
  return {paths}
}

function toBatch(p,role='core') {
  return {grid:p.grid,sec:p.sec,role,jobs:bundles(p,role)}
}

// Only the most recent job of each hand affects the next transition. Paths
// reaching the same pair of jobs share all future costs and constraints.
// Keep three distinct in-window prefixes per state, ignoring duplicate ways
// to enter/exit. No global beam cutoff for long tap sequences.
function solveTaps(batches) {
  let paths=[{last:{},score:0,steps:[],prefix:''}]
  for(const batch of batches) {
    if(!batch.jobs) return {pending:'同格任务未能分配，需复核',grid:batch.grid}
    const states=new Map()
    for(const p of paths) for(const order of ['LR','RL']) {
      const next=extend(p,batch,order)
      if(!next) continue
      next.prefix=p.prefix+(batch.role==='core'?order.slice(0,batch.jobs.length):'')
      const key=JSON.stringify([next.last.L?.ids,next.last.R?.ids])
      if(!states.has(key)) states.set(key,new Map())
      const group=states.get(key)
      const previous=group.get(next.prefix)
      if(!previous || next.score<previous.score) group.set(next.prefix,next)
    }
    if(!states.size) return {pending:'候选均与尚未释放的长押冲突，需复核',grid:batch.grid}
    paths=[...states.values()].flatMap(g=>[...g.values()].sort((a,b)=>a.score-b.score).slice(0,3))
  }
  return {paths:paths.sort((a,b)=>a.score-b.score)}
}

// Seed any carried holds from their original onset. Starting the window with
// two free hands would introduce impossible solutions.
function planWindow(chart,i,j,taps) {
  const ps=chart.points
  const first=ps[i].sec
  const entering=chart.holds.filter(h=>h.at<first && h.release>first+EPS)
  const prior=ps[i-1], next=ps[j+1]
  const keep=p=>p && !p.objects.some(h=>h.branches)
  let a=keep(prior)?i-1:i, b=keep(next)?j+1:j
  const excluded=[]
  if(taps) {
    // A previous slide can overlap only the optional entry context. Record
    // the missing approach instead of blocking a whole independent phrase.
    if(chart.branches.some(x=>x.at<=ps[j].sec+EPS && x.end>=first-EPS))
      return {pending:'片段内或边界有轨迹，需联合评估'}
    if(prior && (a===i || chart.branches.some(x=>x.at<first && x.end>=prior.sec-EPS))) {
      a=i
      excluded.push(prior.grid)
    }
    if(next && (b===j || chart.branches.some(x=>x.at<=next.sec+EPS && x.end>ps[j].sec))) {
      b=j
      excluded.push(next.grid)
    }
  }
  if(chart.branches.some(x=>x.at<=ps[b].sec && x.end>ps[a].sec+EPS))
    return {pending:'入口或片段内存在未完成轨迹，需联合评估'}
  const carry=chart.holds.filter(h=>h.at<ps[a].sec && h.release>ps[a].sec+EPS)
  const batches=[]
  for(const at of [...new Set(carry.map(h=>h.at))].sort((x,y)=>x-y)) {
    const p=ps.find(p=>p.sec===at)
    batches.push(toBatch({...p,objects:carry.filter(h=>h.at===at)},'carry'))
  }
  for(let k=a;k<=b;k++) batches.push(toBatch(ps[k],k<i?'entry':k>j?'exit':'core'))
  const {paths,...issue}=taps?solveTaps(batches):solve(batches)
  if(!paths) return issue
  const options=[], seen=new Set()
  for(const {score,steps} of paths) {
    const order=steps.filter(t=>t.role==='core').map(t=>t.hand).join('')
    if(seen.has(order)) continue
    const option={score,order,steps}
    if(taps) {
      let offset=0
      option.byGrid=ps.slice(i,j+1).map(p=>{
        const hands=order.slice(offset,offset+p.objects.length)
        offset+=p.objects.length
        return {grid:p.grid,hands}
      })
    }
    options.push(option)
    seen.add(order)
    if(options.length===3) break
  }
  const note=excluded.length?'相邻格 '+excluded.join('、')+' 涉及轨迹，未估算相应衔接。':''
  return {options,entering:entering.map(h=>h.id),...(excluded.length?{excluded}:{}),
    pending:taps?note+'按位移、可用时间与跨侧代价排序。每格按原谱键序列出左右手，双押保留两个动作。未验证实打手法。':
      '按释放时刻约束长押。近邻双触按一手两触点估计，实际可达性待复核。'}
}

export function planHolds(chart,i,j) {
  return planWindow(chart,i,j,false)
}

export function planTaps(chart,i,j) {
  if(!chart.points[i] || !chart.points[j] || i>j ||
    chart.points.slice(i,j+1).some(p=>p.objects.length>2 || p.objects.some(o=>o.type!=='tap')))
    return {pending:'仅支持每格一至两个纯按键点按'}
  return planWindow(chart,i,j,true)
}

// A separate scenario: require the slide origin at nominal launch and the
// endpoint at nominal completion. The interior trajectory is NOT simulated.
export function planArc(chart,branch,targets,withEndpoints=true) {
  const ps=chart.points
  const p=ps.find(q=>q.sec===branch.at)
  const until=Math.max(branch.end,targets.at(-1)?.sec??branch.end)
  const moves=ps.filter(q=>q.sec>branch.at && q.sec<=until+EPS)
  if(moves.length!==targets.length || moves.some((q,i)=>q.grid!==targets[i].grid ||
       q.objects.length!==1 || q.objects[0].type!=='touch'))
    return {pending:'含非单触摸动作，需联合分配'}
  if(chart.holds.some(h=>h.at<=until && h.release>branch.at) ||
     chart.branches.some(b=>b.id!==branch.id && b.end>branch.at+EPS && b.at<=until+EPS))
    return {pending:'伴随长押或其他轨迹，需要联合评估'}
  const batches=[toBatch(p,'head'),...moves.map(q=>toBatch(q,'touch'))]
  const anchors=withEndpoints?[[branch.start,branch.from,'launch'],[branch.end,branch.to,'tail']]:[]
  for(const [sec,key,role] of anchors) {
    const job=task([{id:branch.id,key,at:sec}],null,role)
    const same=batches.find(b=>Math.abs(b.sec-sec)<EPS)
    if(!same) batches.push({sec,jobs:[job]})
    else if(!same.jobs || same.jobs.length>=2) return {pending:'端点同刻有多项任务'}
    else if(!same.jobs.some(t=>t.keys.includes(key))) same.jobs.push(job)
  }
  // For short phrases retain every possible touch order for comparison with
  // observations. Keep only the lowest-cost anchor choices for each order.
  const exact=batches.length<=11
  const {paths,...issue}=solve(batches.sort((a,b)=>a.sec-b.sec),exact?Infinity:48)
  if(!paths) return issue
  const options=[],seen=new Set(),ranking=[]
  for(const {steps,score} of paths) {
    const order=steps.filter(t=>t.role==='touch').map(t=>t.hand).join('')
    if(seen.has(order)) continue
    seen.add(order)
    ranking.push(order)
    if(options.length===3) continue
    const head=steps.find(t=>t.ids.includes(branch.headId)).hand
    const launch=withEndpoints?(steps.find(t=>t.role==='launch')?.hand??head):undefined
    const tail=steps.find(t=>t.role==='tail')?.hand
    options.push({order,head,launch,tail,steps,score})
  }
  return {options,exact,ranking,pending:withEndpoints?'假设按标称时间到达起点和终点。中途轨迹、提前处理与实际占手待核。':
    '只估算星头和触摸，不保证能完成轨迹。'}
}
