// A tap block starts after a gap or a non-tap. A subgroup need not start on its accent.
const pure = p => p.objects.every(o=>o.type==='tap')
const single = p => p.objects.length===1 ? Number(p.objects[0].key) : null
const step = (key,d) => (key+d+7)%8+1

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
    if(occupied.has(k) || Math.abs(ps[k].sec-ps[k-1].sec-interval)>1e-6) break
    const key=single(ps[k])
    // A new single accent starts a fresh phrase, even on the expected key.
    if(key && ps[k].objects[0].break) break
    const expected=trill ? ((k-i)%2 ? b : a) : step(cursor,direction)
    if(key===expected) {
      singles++
      cursor=key
      last=k
      continue
    }
    if(trill || ps[k].objects.length!==2) break
    const chord=ps[k].objects.map(o=>Number(o.key))
    if(!chord.includes(expected)) break
    last=k
    cursor=step(expected,direction)
    // An unrelated second key is retained as evidence only at the endpoint.
    if(!chord.includes(cursor)) break
  }
  if(singles>=4) return {last,interval,direction:trill ? undefined : direction}
}

export function tapGroups(ps,occupied,emit) {
  for(let start=0;start<ps.length;) {
    if(!pure(ps[start])) { start++; continue }
    let end=start
    while(end+1<ps.length && ps[end+1].grid===ps[end].grid+1 && pure(ps[end+1])) end++
    if(ps[start].objects.some(o=>o.break)) {
      for(let i=start;i+3<=end;i++) {
        const trill=extend(ps,i,end,true,occupied)
        const match=trill || extend(ps,i,end,false,occupied)
        if(!match) continue
        const {last,interval,direction}=match
        const cells=ps.slice(i,last+1).map(p=>({grid:p.grid,sec:p.sec,keys:p.objects.map(o=>o.key)}))
        emit(trill?'tapTrill':'tapSweep',i,last,
          trill?'绝赞引入的连续点按中，相邻两键等时往返。':
            '绝赞引入的连续点按中，键位沿圆周同向推进。双押按同一时刻保留，未判定手序。',
          {block:[ps[start].grid,ps[end].grid],interval,direction,cells})
        i=last
      }
    }
    start=end+1
  }
}
