import { slice } from './timeline.mjs'
import { planArc, planHolds, planTaps } from './assign.mjs'
import { planMotion } from './arc-motion.mjs'
import { candidates } from './hands.mjs'
import { tapGroups } from './tap-groups.mjs'
import { phrases } from './phrases.mjs'

const hasStar = p => p.objects.some(h => h.branches)
const isTouch = h => h.type === 'touch' || h.type === 'touchHold'
const close = (a,b) => Math.abs(a-b) < 1e-6
const delta = (a,b) => (Number(b)-Number(a)+12)%8-4
const compact = p => p && ({ grid:p.grid, line:p.line, sec:p.sec, note:p.note })

// Consecutive matches with a bounded gap. No implicit reset at bar lines.
function runs(items, adjacent) {
  const groups = []
  for (const item of items) {
    if (!groups.length || !adjacent(groups.at(-1).at(-1),item)) groups.push([])
    groups.at(-1).push(item)
  }
  return groups
}

function rollAt(points, i) {
  const p = points[i]
  if (!p.objects.every(h=>h.type==='tap') || !p.objects.some(h=>h.break)) return
  const next=points[i+1], after=points[i+2]
  if(!after || next.objects.length!==1 || after.objects.length!==1) return
  // Infer the anchor from the next two steps. Slash order does not indicate
  // which of several simultaneous breaks continues the run.
  const key=next.objects[0].key
  const forward=delta(key,after.objects[0].key)
  if(Math.abs(forward)!==1) return
  const accent=p.objects.find(h=>h.break && delta(h.key,key)===forward)
  if(!accent) return
  const keys = [accent.key]
  let direction
  for (let j=i+1; j<points.length; j++) {
    const q = points[j], h=q.objects[0]
    if (q.beat-points[j-1].beat > 0.25+1e-7 || q.objects.length!==1 || h.type!=='tap' || h.break) break
    const step = delta(keys.at(-1),h.key)
    if (Math.abs(step)!==1 || (direction && step!==direction)) break
    direction = step
    keys.push(h.key)
  }
  if (keys.length>=3) return { i, beat:p.beat, grid:p.grid, at:p.sec, keys, direction,
    onset:p.objects.map(o=>o.raw),lastGrid:points[i+keys.length-1].grid }
}

// Keep periodic accents as a second description of the same phrase.
// A possible closing accent does not extend the primary roll automatically.
function alternatingAccents(ps,group,end) {
  if(group.length<3) return
  const period=group[1].at-group[0].at
  const marks=group.map(g=>ps[g.i])
  const tail=ps[end+1]
  if(tail && close(tail.sec-marks.at(-1).sec,period) &&
     tail.objects.every(o=>o.type==='tap' && o.break)) marks.push(tail)
  if(marks.length<4 || !marks.every((p,i)=>p.objects.every(o=>o.break) &&
    [1,2].includes(p.objects.length) && (!i || (close(p.sec-marks[i-1].sec,period) &&
      p.objects.length!==marks[i-1].objects.length)))) return
  return {period,marks:marks.map(compact)}
}

// Compare repeated star anchors while allowing extra non-star events in the gaps.
function themes(points, emit) {
  const stars=points.map((p,i)=>({p,i})).filter(x=>hasStar(x.p))
  const index=new Map()
  for (let j=0; j+2<stars.length; j++) {
    const triplet=stars.slice(j,j+3)
    const key=triplet.map(({p})=>p.note+'@'+(p.beat-triplet[0].p.beat).toFixed(5)).join('|')
    const first=index.get(key)
    if (!first) { index.set(key,triplet); continue }
    if (first[2].i>=triplet[0].i) continue
    const extras = seq=>points.slice(seq[0].i,seq[2].i).filter(p=>!hasStar(p))
    const old=extras(first)
    const added=extras(triplet).filter(p=>!old.some(q=>q.note===p.note &&
      close(p.beat-triplet[0].p.beat,q.beat-first[0].p.beat)))
    emit('theme', triplet[0].i, triplet[2].i,
      '连续三组星格的原始物件和相对拍位相同，比较间隙新增物件。',
      {reference:first.map(x=>compact(x.p)),anchors:triplet.map(x=>compact(x.p)),added:added.map(compact)})
  }
}

// Manual inspection stays outside the automatic predictions and their scores.
export function inspectTaps(chart,range) {
  if(!/^\d+-\d+$/.test(range)) throw Error('点按范围请按起格-止格填写')
  const [grid,lastGrid]=range.split('-').map(Number)
  const ps=chart.points
  const i=ps.findIndex(p=>p.grid===grid),j=ps.findIndex(p=>p.grid===lastGrid)
  if(i<0||j<i) throw Error('起止格须为按时间先后排列的非空格')
  const cells=ps.slice(i,j+1)
  return {grid,lastGrid,from:ps[i].sec,to:ps[j].sec+240/(ps[j].bpm*ps[j].div),
    count:cells.length,objects:cells.reduce((n,p)=>n+p.objects.length,0),hands:planTaps(chart,i,j)}
}

export function analyze(chart,{extended=true}={}) {
  const ps=chart.points, out=[]
  const endOf=p=>p.sec+240/(p.bpm*p.div)
  function emit(kind,i,j,reason,evidence,to=endOf(ps[j])) {
    const start=ps[i].sec
    const { incoming, outgoing }=slice(chart,start,to)
    out.push({kind,from:start,to,grid:ps[i].grid,lastGrid:ps[j].grid,
      line:ps[i].line,lastLine:ps[j].line,prior:compact(ps[i-1]),next:compact(ps[j+1]),
      incoming,outgoing,reason,evidence})
  }
  const rolls=[], explicit=[], pairs=[]
  const sharedArcs=new Map()
  for (const [i,p] of ps.entries()) {
    const roll=rollAt(ps,i)
    if (roll) rolls.push(roll)
    if (p.objects.some(h=>h.type==='hold') && p.objects.some(isTouch)) pairs.push(i)
    for (const h of p.objects.filter(o=>o.branches)) {
      const timed=h.branches.filter(b=>b.explicit)
      if (timed.length) explicit.push({i,key:h.key,beat:p.beat,id:h.id,at:p.sec,branches:timed})
      for (const b of h.branches) {
        const longMove=b.move*p.bpm/60>=4
        const longWait=b.wait>=2 && b.explicit
        if (!longMove && !longWait) continue
        let j=i
        while (j+1<ps.length && ps[j+1].sec<b.end) j++
        const inside=ps.slice(i+1,j+1)
        // A rounded Simai time may put the final touch a few microseconds outside the interval.
        const nearTail=ps[j+1] && Math.abs(ps[j+1].sec-b.end)<0.001 ? ps[j+1] : undefined
        const touches=inside.concat(nearTail||[]).filter(q=>q.sec>=b.start && q.objects.some(isTouch))
        if (longMove && touches.length>=2) {
          // Fold only sibling paths covering the exact same touch sequence.
          const key=h.id+'@'+touches.map(t=>t.grid).join(',')
          const previous=sharedArcs.get(key)
          if(previous) {
            previous.branches.push(b)
            if(b.end>previous.branch.end) Object.assign(previous,{branch:b,j})
          } else sharedArcs.set(key,{i,j,branch:b,branches:[b],touches})
        }
        if (longWait)
          emit('delayed',i,j,'显式等待至少两秒，分开记录等待期物件与启动附近的长押。',
            {branch:b,waitingGrids:inside.filter(q=>q.sec<b.start-0.001).map(q=>q.grid),
              launchHolds:chart.holds.filter(o=>Math.abs(o.at-b.start)<0.001)}, b.end)
      }
    }
  }
  for(const {i,j,branch,branches,touches} of sharedArcs.values()) {
    emit('arcTouch',i,j,'长轨迹运动期间或尾点附近出现连续触摸，保留剩余轨迹，不推定持续占手。',
      {branch,branches,touches:touches.map(compact),hands:candidates(chart,branch,touches),
        endpoints:planArc(chart,branch,touches),motion:planMotion(chart,branch,touches)},branch.end)
  }
  for (const group of runs(explicit,(a,b)=>a.key===b.key && b.i===a.i+1 && b.beat-a.beat<=1)) {
    if (group.length<2) continue
    const end=Math.max(...group.flatMap(h=>h.branches.map(b=>b.end)))
    let j=group.at(-1).i
    while (j+1<ps.length && ps[j+1].sec<end) j++
    emit('waitRun',group[0].i,j,'同键连续显式等待，按头和轨迹启动分别排序。',{heads:group},end)
  }
  const occupied=new Set()
  for (const group of runs(rolls,(a,b)=>b.beat-a.beat<=1+1e-7 &&
    b.i===a.i+a.keys.length)) {
    if (group.length<2) continue
    const last=group.at(-1)
    const end=last.i+last.keys.length-1
    for(let k=group[0].i;k<=end;k++) occupied.add(k)
    emit('roll',group[0].i,end,
      '绝赞起组，后接至少两个相邻同向点按，组间没有额外物件。',
      {groups:group,alternation:alternatingAccents(ps,group,end),hands:planTaps(chart,group[0].i,end)})
  }
  for (const group of runs(pairs,(a,b)=>ps[b].beat-ps[a].beat<=4+1e-7 &&
    !ps.slice(a,b+1).some(hasStar))) {
    if (group.length<2) continue
    const triples=group.filter(i=>ps[i].objects.filter(isTouch).length>=2)
    emit('holdTouch',group[0],group.at(-1),'长押与触摸同格重复出现，间隔不超过四拍且中间无新星头。',
      {pairs:group.map(i=>ps[i].grid),multiTouch:triples.map(i=>compact(ps[i])),
        hands:planHolds(chart,group[0],group.at(-1))})
  }
  themes(ps,emit)
  tapGroups(ps,occupied,(kind,i,j,reason,evidence)=>
    emit(kind,i,j,reason,{...evidence,hands:planTaps(chart,i,j)}))
  const reasons={
    repeatedUnits:'至少三组等长、等时的绝赞起组。组内同键连击、两键重复或双押后连击，允许各组换位。',
    anchors:'多个绝赞引入的同向点按段相接。允许间隔随分音和速度变化，保留每段的方向与重复次数。',
    metrical:'连续绕键和重复短型占用相同数量的等时点按，按这些等长单元分组。',
    alternatingPair:'两个非相邻绝赞键按相同间隔周期重复。',
    repeatedCell:'绝赞在相同键位连续重复，键位改变后再次连续重复。',
    sweep:'连续绝赞单键等时同向绕行。'
  }
  for(const {i,j,type,groups,width,direction} of phrases(ps,{extended})){
    const a=ps[i].grid,b=ps[j].grid
    const local=out.filter(m=>['tapSweep','tapTrill','roll','accentCycle','accentRepeat'].includes(m.kind) &&
      m.grid<=b && a<=m.lastGrid)
    // Never silently truncate an established group at a phrase boundary.
    if(local.some(m=>m.grid<a || m.lastGrid>b || (m.grid===a && m.lastGrid===b))) continue
    const evidence={type,groups,width,direction,hands:planTaps(chart,i,j),
      local:local.map(({kind,grid,lastGrid})=>({kind,grid,lastGrid}))}
    for(const m of local) out.splice(out.indexOf(m),1)
    if(type==='sweep') {
      const cells=ps.slice(i,j+1).map(p=>({grid:p.grid,sec:p.sec,keys:[p.objects[0].key],breaks:[p.objects[0].key]}))
      emit('tapSweep',i,j,reasons[type],{...evidence,cells,block:[a,b],firstBreak:a,interval:ps[i+1].sec-ps[i].sec})
    } else emit('tapPhrase',i,j,reasons[type],evidence)
  }
  return out.sort((a,b)=>a.from-b.from)
}
