// A composite phrase, local motion and accent rhythm are independent observations.
// Never expand a main span just to include the last rhythmic accent.
const kinds={tapSweep:'tapSweep',tapTrill:'tapTrill',roll:'roll',tapPhrase:'roll',
  accentRepeat:'roll',accentCycle:'accentCycle'}
const tap=p=>p.objects.every(o=>o.type==='tap')
const marked=p=>p.objects.some(o=>o.break)

// Find maximal equal-time runs of alternating all-break single and double cells.
// A gap, a non-tap or a mixed break chord cuts the search. Ordinary taps can
// separate accents. Four anchors are required to observe a complete second cycle.
function pulses(points) {
  const found=[]
  let marks=[],period
  function flush() {
    if(marks.length>=4) found.push({marks,period})
    marks=[]
    period=undefined
  }
  for(const [i,p] of points.entries()) {
    if(!tap(p) || (i && p.grid!==points[i-1].grid+1)) flush()
    if(!tap(p) || !marked(p)) continue
    if(p.objects.length>2 || !p.objects.every(o=>o.break)) { flush(); continue }
    const prev=marks.at(-1)
    if(prev) {
      const dt=p.sec-prev.sec
      if(prev.objects.length===p.objects.length) flush()
      else {
        if(period!==undefined && Math.abs(dt-period)>1e-6) {
          flush()
          marks.push(prev)
        }
        period=dt
      }
    }
    marks.push(p)
  }
  flush()
  return found
}

export function tapLayers(chart,matches,{legacy=false}={}) {
  const {points,meta}=chart
  const song=meta.songId?String(meta.songId).padStart(6,'0'):meta.title||'local'
  const index=new Map(points.map((p,i)=>[p.grid,i]))
  const rows=[]
  function push(layer,kind,grid,lastGrid,details={}) {
    const cells=points.slice(index.get(grid),index.get(lastGrid)+1)
    const a=cells[0],b=cells.at(-1)
    rows.push({song,slot:meta.slot,layer,kind,grid,lastGrid,from:a.sec,to:b.sec+240/(b.bpm*b.div),
      line:a.line,lastLine:b.line,accents:cells.filter(marked).map(p=>p.grid),...details})
  }
  for(const m of matches) {
    const kind=kinds[m.kind]
    if(!kind) continue
    push('main',kind,m.grid,m.lastGrid,{source:m.kind})
    const parent={parentGrid:m.grid,parentLastGrid:m.lastGrid}
    if(m.kind==='tapPhrase') {
      for(const {kind,grid,lastGrid,...motion} of m.evidence.groups)
        push('part',kind,grid,lastGrid,{...parent,...motion})
    }
    if(m.kind==='roll') {
      for(const g of m.evidence.groups) {
        push('part','tapSweep',g.grid,g.lastGrid,{...parent,direction:g.direction,
          onset:g.onset,path:g.keys})
      }
    }
    if(m.kind==='accentRepeat') {
      for(const c of m.evidence.cells) push('part','singleCell',c.grid,c.grid,parent)
    }
  }
  const rhythms=legacy?matches.flatMap(m=>m.evidence.alternation?[m.evidence.alternation]:[]):pulses(points)
  for(const {period,marks} of rhythms) {
    const grid=marks[0].grid,lastGrid=marks.at(-1).grid
    push('accent','alternating',grid,lastGrid,{period,
      sizes:marks.map(p=>points[index.get(p.grid)].objects.length),
      related:rows.filter(r=>r.layer==='main' && r.grid<=lastGrid && grid<=r.lastGrid)
        .map(r=>[r.grid,r.lastGrid])})
  }
  return rows
}
