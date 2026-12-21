// A tap block starts after a gap or a non-tap. A subgroup need not start on its accent.
const pure = p => p.objects.every(o=>o.type==='tap')
const single = p => p.objects.length===1 ? Number(p.objects[0].key) : null
const step = (key,d) => (key+d+7)%8+1
const accent = p => p.objects.some(o=>o.break)
const sameTime = (a,b) => Math.abs(a-b)<=1e-6

// Test repeated notes as pairs, retaining the time of each strike.
function pairedSweep(ps,i,limit,occupied) {
  const first=single(ps[i])
  if(!first || i+7>limit || first!==single(ps[i+1])) return
  const second=single(ps[i+2])
  const direction=step(first,1)===second ? 1 : step(first,-1)===second ? -1 : 0
  if(!direction) return
  const interval=ps[i+1].sec-ps[i].sec
  let key=first, k=i
  for(;k+1<=limit;k+=2) {
    if([k,k+1].some(j=>occupied.has(j) || single(ps[j])!==key ||
      (j>i && (accent(ps[j]) || !sameTime(ps[j].sec-ps[j-1].sec,interval))))) break
    key=step(key,direction)
  }
  if(k-i>=8) return {last:k-1,interval,direction,strikes:2}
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

// Require four independently timed single taps. On a sweep, a chord can
// cover adjacent positions at one instant, never two successive timestamps.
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
    if(key && accent(ps[k]) && (singles<4 || (k<limit && ps[k+1].sec-ps[k].sec<=interval+1e-6))) break
    const expected=trill ? ((k-i)%2 ? b : a) : step(cursor,direction)
    if(key===expected) {
      singles++
      cursor=key
      last=k
      continue
    }
    if(trill || ps[k].objects.length!==2 ||
       (k+3<=limit && chordCycle(ps,k,k+3,occupied))) break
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
  if(singles>=4) return {last,interval,direction:trill ? undefined : direction}
}

export function tapGroups(ps,occupied,emit) {
  for(let start=0;start<ps.length;) {
    if(!pure(ps[start])) { start++; continue }
    let end=start
    while(end+1<ps.length && ps[end+1].grid===ps[end].grid+1 && pure(ps[end+1])) end++
    const anchor=ps.slice(start,end+1).find(accent)
    if(anchor) {
      for(let i=start;i+3<=end;i++) {
        const trill=extend(ps,i,end,true,occupied)
        const match=trill || extend(ps,i,end,false,occupied) || pairedSweep(ps,i,end,occupied) ||
          chordCycle(ps,i,end,occupied)
        if(!match) continue
        const {last,interval,direction,strikes,cycle}=match
        const cells=ps.slice(i,last+1).map(p=>({grid:p.grid,sec:p.sec,keys:p.objects.map(o=>o.key),
          breaks:p.objects.filter(o=>o.break).map(o=>o.key)}))
        emit(cycle?'accentCycle':trill?'tapTrill':'tapSweep',i,last,
          cycle?'同一组双押等间隔重复，绝赞标记在两个键之间交替。':
          trill?'相邻两键等时往返。':strikes?'每键连打两次，沿圆周同向推进。':
            '键位沿圆周同向推进。双押按同一时刻保留，未判定手序。',
          {block:[ps[start].grid,ps[end].grid],firstBreak:anchor.grid,interval,direction,strikes,cycle,cells})
        i=last
      }
    }
    start=end+1
  }
}
