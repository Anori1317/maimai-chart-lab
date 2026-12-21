// A tap block starts after a gap or a non-tap. A subgroup need not start on its accent.
const pure = p => p.objects.every(o=>o.type==='tap')
const single = p => p.objects.length===1 ? Number(p.objects[0].key) : null
const step = (key,d) => (key+d+7)%8+1
const accent = p => p.objects.some(o=>o.break)
const sameTime = (a,b) => Math.abs(a-b)<=1e-6

// Retain every strike. A break may mark the start of a new repeated key.
function repeatedSweep(ps,i,limit,occupied) {
  const first=single(ps[i])
  if(!first || i+7>limit || first!==single(ps[i+1])) return
  if(i>0 && ps[i-1].grid+1===ps[i].grid && pure(ps[i-1]) &&
     single(ps[i-1])===first && !accent(ps[i]) && !occupied.has(i-1) &&
     sameTime(ps[i].sec-ps[i-1].sec,ps[i+1].sec-ps[i].sec)) return
  let strikes=2
  while(i+strikes<=limit && single(ps[i+strikes])===first) strikes++
  if(i+4*strikes>limit+1) return
  const second=single(ps[i+strikes])
  const direction=step(first,1)===second ? 1 : step(first,-1)===second ? -1 : 0
  if(!direction) return
  const interval=ps[i+1].sec-ps[i].sec
  let key=first, k=i
  groups: for(;k+strikes-1<=limit;k+=strikes) {
    for(let j=k;j<k+strikes;j++) {
      if(occupied.has(j) || single(ps[j])!==key || (j>k && accent(ps[j])) ||
         (j>i && !sameTime(ps[j].sec-ps[j-1].sec,interval))) break groups
    }
    key=step(key,direction)
  }
  if(k-i>=4*strikes) return {last:k-1,interval,direction,strikes}
}

// Compare unordered pairs on the ring. At the 8/1 boundary the two written
// keys can swap order. Neither a particular hand nor a lane is implied.
function parallelSweep(ps,i,limit,occupied) {
  const pair=p=>p.objects.map(o=>Number(o.key))
  if(i+2>limit || ps[i].objects.length!==2 || occupied.has(i)) return
  const initial=pair(ps[i])
  if(initial[0]===initial[1]) return
  const interval=ps[i+1].sec-ps[i].sec
  for(const direction of [1,-1]) {
    let keys=initial,k=i+1
    for(;k<=limit;k++) {
      if(occupied.has(k) || ps[k].objects.length!==2 ||
         !sameTime(ps[k].sec-ps[k-1].sec,interval)) break
      keys=keys.map(n=>step(n,direction))
      const actual=pair(ps[k])
      if(!keys.every(n=>actual.includes(n))) break
    }
    if(k-i>=3) return {last:k-1,interval,direction,parallel:true}
  }
}

// The key set stays fixed while the break switches sides. Slash order is immaterial.
function chordCycle(ps,i,limit,occupied) {
  const pair=p=>p.objects.map(o=>o.key).sort().join('/')
  const marked=p=>p.objects.filter(o=>o.break).map(o=>o.key)
  if(ps[i].objects.length!==2 || marked(ps[i]).length!==1) return
  const keys=pair(ps[i]), interval=ps[i+1].sec-ps[i].sec
  let k=i
  for(;k<=limit;k++) {
    const p=ps[k], marks=marked(p)
    if(occupied.has(k) || pair(p)!==keys || marks.length!==1) break
    if(k>i && (!sameTime(p.sec-ps[k-1].sec,interval) || marks[0]===marked(ps[k-1])[0])) break
  }
  if(k-i>=4) return {last:k-1,interval,cycle:2}
}

// Require four timed cells. A terminal chord can complete three singles;
// an interior chord never substitutes for two timestamps.
function extend(ps,i,limit,trill,occupied) {
  const a=single(ps[i]), b=single(ps[i+1])
  if (!a || !b || occupied.has(i) || occupied.has(i+1) || ps[i+1].objects[0].break) return
  const direction = step(a,1)===b ? 1 : step(a,-1)===b ? -1 : 0
  if (!direction) return
  const interval=ps[i+1].sec-ps[i].sec
  let last=i+1, singles=2, cursor=b
  for(let k=i+2;k<=limit;k++) {
    if(occupied.has(k) || !sameTime(ps[k].sec-ps[k-1].sec,interval)) break
    const key=single(ps[k])
    // Keep a closing accent after a confirmed run, but never borrow a new onset.
    if(key && accent(ps[k]) && k<limit && ps[k+1].sec-ps[k].sec<=interval+1e-6) break
    const expected=trill ? ((k-i)%2 ? b : a) : step(cursor,direction)
    if(key===expected) {
      singles++
      cursor=key
      last=k
      continue
    }
    if(trill || ps[k].objects.length!==2 ||
       (k+3<=limit && chordCycle(ps,k,k+3,occupied)) ||
       (k+2<=limit && parallelSweep(ps,k,k+2,occupied))) break
    const chord=ps[k].objects.map(o=>Number(o.key))
    if(!chord.includes(expected)) break
    cursor=step(expected,direction)
    if(!chord.includes(cursor)) {
      // Leave a separating chord between two independently supported runs.
      if(k+4>limit || !(extend(ps,k+1,k+4,true,occupied) ||
          extend(ps,k+1,k+4,false,occupied))) last=k
      break
    }
    last=k
  }
  const closingPair=singles===3 && last===limit && last===i+3 &&
    ps[last].objects.length===2 && accent(ps[last])
  if(singles>=4 || closingPair) return {last,interval,direction:trill ? undefined : direction}
}

// Three taps are usually too little evidence. Require a separate occurrence
// with the same direction, accent placement and beat spacing in this chart.
function shortSweeps(ps,occupied){
  const repeats=new Map(),matched=new Map()
  const linked=i=>ps[i]&&ps[i+1]&&pure(ps[i])&&pure(ps[i+1])&&ps[i].grid+1===ps[i+1].grid
  for(let i=0;i+2<ps.length;i++){
    if(linked(i-1)||!linked(i)||!linked(i+1)||linked(i+2)) continue
    const cells=ps.slice(i,i+3)
    if(cells.some((p,k)=>!single(p)||occupied.has(i+k)) || !cells.some(accent)) continue
    const [a,b,c]=cells.map(single)
    const direction=[1,-1].find(d=>step(a,d)===b&&step(b,d)===c)
    const interval=cells[1].sec-cells[0].sec,beat=cells[1].beat-cells[0].beat
    if(!direction || !sameTime(beat,cells[2].beat-cells[1].beat) ||
       !sameTime(interval,cells[2].sec-cells[1].sec)) continue
    const key=[direction,beat.toFixed(6),...cells.map(accent)].join('/')
    if(!repeats.has(key)) repeats.set(key,[])
    repeats.get(key).push({i,interval,direction})
  }
  for(const set of repeats.values()) if(set.length>=2){
    for(const {i,interval,direction} of set) matched.set(i,{interval,direction,last:i+2,
      counterpart:ps[set[0].i===i?set[1].i:set[0].i].grid})
  }
  return matched
}

// Three or more separated single-cell accents. Require identical objects
// (including modifiers), constant spacing and no intervening action.
function spacedAccents(ps,occupied,emit) {
  const eligible=i=>!occupied.has(i) && pure(ps[i]) && accent(ps[i]) &&
    (i===0 || ps[i-1].grid+1<ps[i].grid || !pure(ps[i-1])) &&
    (i+1===ps.length || ps[i].grid+1<ps[i+1].grid || !pure(ps[i+1]))
  const signature=p=>p.objects.map(o=>o.raw).sort().join('/')
  for(let i=0;i+2<ps.length;i++) {
    if(!eligible(i)) continue
    const key=signature(ps[i]),interval=ps[i+1].sec-ps[i].sec
    let j=i
    while(j+1<ps.length && eligible(j+1) && signature(ps[j+1])===key &&
          ps[j+1].beat-ps[j].beat<=1+1e-7 && sameTime(ps[j+1].sec-ps[j].sec,interval)) j++
    if(j-i<2) continue
    const cells=ps.slice(i,j+1).map(cell)
    emit('accentRepeat',i,j,'相同绝赞点按隔空格重复至少三次，相邻组间隔相等且不超过一拍。',
      {block:[ps[i].grid,ps[j].grid],firstBreak:ps[i].grid,interval,cells})
    i=j
  }
}

const cell=p=>({grid:p.grid,sec:p.sec,keys:p.objects.map(o=>o.key),
  breaks:p.objects.filter(o=>o.break).map(o=>o.key)})

export function tapGroups(ps,occupied,emit) {
  spacedAccents(ps,occupied,emit)
  const brief=shortSweeps(ps,occupied)
  for(let start=0;start<ps.length;) {
    if(!pure(ps[start])) { start++; continue }
    let end=start
    while(end+1<ps.length && ps[end+1].grid===ps[end].grid+1 && pure(ps[end+1])) end++
    const anchor=ps.slice(start,end+1).find(accent)
    if(anchor) {
      for(let i=start;i+2<=end;i++) {
        const trill=extend(ps,i,end,true,occupied)
        const match=trill || brief.get(i) || extend(ps,i,end,false,occupied) || repeatedSweep(ps,i,end,occupied) ||
          chordCycle(ps,i,end,occupied) || parallelSweep(ps,i,end,occupied)
        if(!match) continue
        const {last,interval,direction,strikes,cycle,parallel,counterpart}=match
        const cells=ps.slice(i,last+1).map(cell)
        emit(cycle?'accentCycle':trill?'tapTrill':'tapSweep',i,last,
          counterpart?'三音短阶梯，格 '+counterpart+' 另有同方向、同拍距和同重音位置的对应段。':
          cycle?'同一组双押等间隔重复，绝赞标记在两个键之间交替。':
          parallel?'双押的两个键同时沿圆周逐格同向推进。':
          trill?'相邻两键等时往返。':strikes?'每键连打 '+strikes+' 次，沿圆周同向推进。':
            '键位沿圆周同向推进。双押按同一时刻保留，未判定手序。',
          {block:[ps[start].grid,ps[end].grid],firstBreak:anchor.grid,interval,direction,strikes,cycle,parallel,counterpart,cells})
        i=last
      }
    }
    start=end+1
  }
}
