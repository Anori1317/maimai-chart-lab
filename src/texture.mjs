// Supplemental observations. These do not participate in the main phrase score.
const EPS=1e-6
// Decimal waits rounded to milliseconds can differ slightly from beat-derived
// waits. Only group launch differences above this floor as distinct.
const LAUNCH_EPS=0.001
const same=(a,b)=>Math.abs(a-b)<=EPS
const cell=({grid,line,sec,note})=>({grid,line,sec,note})
const label={
  tapAlternation:'两键交替',tapJack:'同键纵连',chordRepeat:'固定双押重复',
  chordParallel:'双押同步绕行',chordMirror:'镜像双押推进',
  splitLaunch:'同格错时启动',launchInversion:'星轨启动逆序',
  retimedLaunch:'变等待启动',slideTouch:'星轨与触摸同窗',
  tapBasicAlternation:'基础两键交替（保留叠加标记）',
  tapBasicJack:'基础同键纵连（保留叠加标记）'
}

// Strict supplemental tap cell: accent-free plain taps, matching the original definition.
function plain(p) {
  if(p.objects.length>2 || !p.objects.every(o=>o.type==='tap' && !o.break)) return
  const keys=p.objects.map(o=>+o.key).sort((a,b)=>a-b)
  if(keys.length===1) return keys
  if(keys[0]!==keys[1]) return keys
}

// Loose basic tap cell: match by head key and rhythm only. Accent taps and
// star-head modifiers stay on the original object; launch tracks are still
// analyzed separately by the star rules below. Holds and touches reject here.
function plainBasic(p) {
  if(p.objects.length>2 || !p.objects.every(o=>o.type==='tap' || o.type==='star')) return
  const keys=p.objects.map(o=>+o.key).sort((a,b)=>a-b)
  if(keys.length===1) return keys
  if(keys[0]!==keys[1]) return keys
}

// EX taps are already accepted by the strict pass; this flag only marks cells the
// strict matcher rejects: accent taps and star heads with their retained branches.
const carriesModifier=o=>!!o.break || !!o.branches

const step=(n,d)=>(n-1+d+8)%8+1
function motion(a,b) {
  if(a[0]===b[0] && a[1]===b[1]) return 'fixed'
  // Search unordered assignments. A reflection moves each key one position
  // in opposite directions. Its axis stays fixed even across the 8/1 seam.
  for(const d of [1,-1]) {
    if(!b.includes(step(a[0],d))) continue
    if(b.includes(step(a[1],d))) return d
    if(step(a[0],d)!==step(a[1],-d) && b.includes(step(a[1],-d))) return 'mirror'
  }
}

// Empty grid cells are not actions. Equal seconds are checked against the
// original onset grid, so changing division does not by itself split a run.
function tapRuns(points,emit) {
  const keys=points.map(plain)
  for(let i=0;i+2<points.length;i++) {
    const a=keys[i],b=keys[i+1]
    if(!a || a.length!==b?.length) continue
    const interval=points[i+1].sec-points[i].sec
    if(interval>0.25+EPS || points[i+1].beat-points[i].beat>0.5+EPS) continue
    const pair=a.length===2,style=pair?motion(a,b):a[0]===b[0]?'fixed':'alternate'
    if(!style) continue
    let j=i+1
    while(j+1<points.length && keys[j+1]?.length===a.length) {
      const p=points[j+1]
      if(p.beat-points[j].beat>0.5+EPS || !same(p.sec-points[j].sec,interval)) break
      if(pair ? motion(keys[j],keys[j+1])!==style : keys[j+1][0]!==keys[j-1][0]) break
      j++
    }
    if(j-i+1<(style==='alternate'?4:3)) continue
    const kind=pair?(style==='fixed'?'chordRepeat':style==='mirror'?'chordMirror':'chordParallel'):
      style==='fixed'?'tapJack':'tapAlternation'
    const evidence={interval,keys:keys.slice(i,j+1)}
    if(typeof style==='number') evidence.direction=style
    if(style==='mirror') evidence.keySumMod8=(a[0]+a[1])%8
    const detail={
      tapJack:'同一键连续出现',tapAlternation:'不同两键逐次轮换，未推断手别',
      chordRepeat:'相同两键同时重复',chordMirror:'两个键各向相反方向移动一格，对称轴不变',
      chordParallel:'两个键同时沿圆周'+(style===1?'顺':'逆')+'时针前进一格'
    }
    emit(kind,points.slice(i,j+1),detail[kind]+'。共 '+(j-i+1)+' 个无绝赞时刻，间隔 '+
      (interval*1000).toFixed(1)+' 毫秒。',evidence)
    // Consecutive shapes can share a pivot cell but not a whole transition.
    i=j-1
  }
}

// Second, basic pass for single-key runs whose cells carry accent taps or star
// heads. The strict pass above already reports plain and EX runs, so this pass
// only emits a shape when at least one cell keeps its modifier on the original object.
function basicRuns(points,emit) {
  const keys=points.map(plainBasic)
  let i=0
  while(i+1<points.length) {
    const a=keys[i],b=keys[i+1]
    if(!a || a.length!==b?.length || a.length!==1) { i++; continue }
    const interval=points[i+1].sec-points[i].sec
    if(interval>0.25+EPS || points[i+1].beat-points[i].beat>0.5+EPS) { i++; continue }
    const style=a[0]===b[0]?'fixed':'alternate'
    let j=i+1
    while(j+1<points.length && keys[j+1]?.length===1) {
      const p=points[j+1]
      if(p.beat-points[j].beat>0.5+EPS || !same(p.sec-points[j].sec,interval)) break
      if(keys[j+1][0]!==keys[j-1][0]) break
      j++
    }
    const run=points.slice(i,j+1)
    const hasModifier=run.some(p=>p.objects.some(carriesModifier))
    if(run.length>=(style==='alternate'?4:3) && hasModifier) {
      const kind=style==='fixed'?'tapBasicJack':'tapBasicAlternation'
      const detail={
        tapBasicJack:'同一键连续出现，保留重音与叠加标记，未推断手别',
        tapBasicAlternation:'不同两键逐次轮换，保留重音与星头叠加标记，未推断手别'
      }
      // Positions are 1-based within the reported run; a chord with several
      // break objects still contributes one hit position.
      const breakPositions=run.flatMap((p,index)=>
        p.objects.some(o=>o.break)?[index+1]:[])
      const evidence={interval,style,keys:keys.slice(i,j+1),
        cells:run.map(p=>({...cell(p),objects:p.objects})),breakPositions}
      emit(kind,run,detail[kind]+'。共 '+run.length+' 个时刻，间隔 '+
        (interval*1000).toFixed(1)+' 毫秒；原始物件与叠加标记保留，滑轨由星轨规则单独识别。',evidence)
      i=j>i+1?j-1:i+1
    } else {
      // A compatible plain segment has no modifier and is already covered by
      // the strict pass, so skip it instead of rescanning every suffix.
      i=j
    }
  }
}

function launches(stars,emit) {
  let run=[]
  function flush() {
    if(run.length>1) emit('retimedLaunch',run.map(s=>s.p),
      '连续星格的显式等待变化，启动间隔与按头间隔不同。',{
        branches:run.flatMap(s=>s.branches),
        gaps:run.slice(1).map((s,i)=>({head:s.p.sec-run[i].p.sec,launch:s.first-run[i].first}))
      })
    run=[]
  }
  for(const [i,s] of stars.entries()) {
    const prev=run.at(-1)
    if(s.last-s.first>LAUNCH_EPS) {
      flush()
      emit('splitLaunch',[s.p],'同一格的星轨按不同等待时间启动。',{
        branches:s.branches,spread:s.last-s.first,
        heads:new Set(s.branches.map(b=>b.headId)).size
      })
    } else {
      const dt=prev && s.p.sec-prev.p.sec
      if(prev && (s.index!==prev.index+1 || s.p.beat-prev.p.beat>1+EPS ||
        s.first<prev.first-LAUNCH_EPS || Math.abs(s.first-prev.first-dt)<=LAUNCH_EPS ||
        !(s.explicit||prev.explicit))) flush()
      run.push(s)
    }
    // At most one inversion record per earlier star cell. Every earlier /
    // later pair of branch IDs is listed only once.
    const later=[],pairs=[],involved=new Set()
    for(let k=i+1;k<stars.length && stars[k].p.sec<s.last-LAUNCH_EPS;k++) {
      const t=stars[k]
      if(t.first>=s.last-LAUNCH_EPS) continue
      later.push(t)
      for(const a of s.branches) for(const b of t.branches) if(b.start<a.start-LAUNCH_EPS) {
        involved.add(a)
        involved.add(b)
        pairs.push({earlierHead:a.id,laterHead:b.id,lead:a.start-b.start})
      }
    }
    if(pairs.length) emit('launchInversion',[s.p,...later.map(t=>t.p)],
      '较晚出现的星头先启动。以各分支的标称启动秒数比较。',{branches:[...involved],pairs})
  }
  flush()
}

// Attribute each actual touch to every relevant branch, once per star cell.
// Tail coincidences are marked separately from positive-duration overlaps.
function contacts(stars,touches,emit) {
  for(const {p,branches} of stars) {
    const points=new Set([p]),linked=new Set(),hits=[]
    for(const {q,o} of touches) {
      const links=[]
      for(const b of branches) {
        const at=o.at,end=o.release??at
        if(at>b.end+EPS || (at<b.start-EPS && end<=b.start+EPS)) continue
        const phase=at<b.start-EPS?'carry':same(at,b.start)?'launch':same(at,b.end)?'tail':'motion'
        links.push({branchId:b.id,phase,overlap:Math.max(0,Math.min(b.end,end)-Math.max(b.start,at))})
        linked.add(b)
      }
      if(!links.length) continue
      points.add(q)
      hits.push({grid:q.grid,id:o.id,key:o.key,at:o.at,release:o.release??o.at,links})
    }
    if(hits.length) emit('slideTouch',[...points].sort((a,b)=>a.grid-b.grid),
      '触摸与星轨的标称运动区间或端点重合。等待期单独出现的触摸不计，未推断实际占手。',
      {branches:[...linked],contacts:hits})
  }
}

export function textures(chart) {
  const result=[],stars=[],touches=[]
  function emit(kind,points,reason,details) {
    const first=points[0],last=points.at(-1)
    const to=Math.max(last.sec+240/(last.bpm*last.div),...(details.branches??[]).map(b=>b.end))
    result.push({kind,label:label[kind],grid:first.grid,lastGrid:last.grid,
      from:first.sec,to,line:first.line,lastLine:last.line,reason,
      evidence:{cells:points.map(cell),...details}})
  }
  for(const [index,p] of chart.points.entries()) {
    const branches=p.objects.flatMap(o=>o.branches??[])
    if(branches.length) {
      const starts=branches.map(b=>b.start)
      stars.push({p,index,branches,first:Math.min(...starts),last:Math.max(...starts),
        explicit:branches.some(b=>b.explicit)})
    }
    for(const o of p.objects) if(o.type==='touch' || o.type==='touchHold') touches.push({q:p,o})
  }
  tapRuns(chart.points,emit)
  basicRuns(chart.points,emit)
  launches(stars,emit)
  contacts(stars,touches,emit)
  return result.sort((a,b)=>a.from-b.from || a.lastGrid-b.lastGrid)
}
