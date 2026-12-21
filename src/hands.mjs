// Rank alternatives for a sparse series of single Touch notes inside a long slide.
// This is a movement estimate, not a judgement simulator. No hand is assigned
// to a slide checkpoint whose actual execution time is unknown.
const side = key => /^[ABDE][1-4]$/.test(key) ? 'R' : /^[ABDE][5-8]$/.test(key) ? 'L' : null

function xy(key) {
  if (key==='C') return [0,0]
  const zone=key.length===1?'A':key[0]
  const angle=(Number(key.at(-1))-('DE'.includes(zone)?1:0.5))*Math.PI/4
  const radius={A:1,B:0.48,D:1,E:0.76}[zone]
  return [Math.sin(angle)*radius,-Math.cos(angle)*radius]
}

export function candidates(chart, branch, targets) {
  const steps=targets.map(t=>chart.points.find(p=>p.grid===t.grid))
  if (!steps.length || steps.some(p=>p.objects.length!==1 || p.objects[0].type!=='touch'))
    return {pending:'含复合物件，需联合分配'}
  const between=chart.points.filter(p=>p.sec>branch.at && p.sec<=steps.at(-1).sec)
  if (between.some(p=>!steps.includes(p)) ||
      chart.holds.some(h=>h.at<=steps.at(-1).sec && h.release>branch.at) ||
      chart.branches.some(b=>b.id!==branch.id && b.end>branch.at && b.at<=steps.at(-1).sec))
    return {pending:'存在其他动作，暂不对触摸单独排序'}

  // Include alternate entry hands. A repeated cross-body reach is possible,
  // but moving rapidly across the panel and reaching across cost more.
  const start=chart.points.find(p=>p.sec===branch.at)
  if (start.objects.length>2 || start.objects.some(h=>!['star','tap'].includes(h.type)))
    return {pending:'入口含未建模动作'}
  const other=start.objects.find(h=>h.id!==branch.headId)
  let paths=['L','R'].map(head=>{
    const opposite=head==='L'?'R':'L'
    const last={ [head]:{key:branch.from,sec:branch.at} }
    if (other) last[opposite]={key:other.key,sec:branch.at}
    return {head,last,score:0,steps:[]}
  })
  for (const p of steps) {
    const key=p.objects[0].key
    const next=[]
    for (const path of paths) for (const hand of ['L','R']) {
      const prev=path.last[hand]
      const gap=prev?p.sec-prev.sec:null
      const a=prev?xy(prev.key):null,b=xy(key)
      const distance=a?Math.hypot(a[0]-b[0],a[1]-b[1]):null
      const cross=!!side(key) && side(key)!==hand
      const cost=(prev?distance/Math.max(gap,0.001):0)+(cross?0.8:0)
      next.push({ head:path.head, last:{...path.last,[hand]:{key,sec:p.sec}},
        score:path.score+cost, steps:[...path.steps,{grid:p.grid,hand,key,gap,distance,cross}] })
    }
    paths=next.sort((a,b)=>a.score-b.score).slice(0,32)
  }
  const unique=new Set(), options=[]
  for (const path of paths) {
    const order=path.steps.map(s=>s.hand).join('')
    if (unique.has(order)) continue
    unique.add(order)
    options.push({head:path.head,order,score:path.score,steps:path.steps})
    if (options.length>=3) break
  }
  return {options,pending:'只评估触摸之间的位移，未扣除轨迹运动时间。需要复核回手、真实触发与星尾。'}
}
