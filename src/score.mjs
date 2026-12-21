// Score inclusive grid intervals. Only comparable labels belong in these inputs.
function validate({song,slot,kind,grid,lastGrid}) {
  if(!song || typeof song!=='string' || !Number.isInteger(slot) || slot<1 ||
     !kind || typeof kind!=='string' || !Number.isInteger(grid) || grid<1 ||
     !Number.isInteger(lastGrid) || lastGrid<grid) throw Error('无效的曲号、槽位、类别或格号')
}

function overlap(a,b) {
  if(a.song!==b.song || a.slot!==b.slot || a.kind!==b.kind) return 0
  const shared=Math.min(a.lastGrid,b.lastGrid)-Math.max(a.grid,b.grid)+1
  return shared<=0 ? 0 : shared/(Math.max(a.lastGrid,b.lastGrid)-Math.min(a.grid,b.grid)+1)
}

export function scoreSpans(refs,predictions) {
  refs.forEach(validate)
  predictions.forEach(validate)
  const options=refs.map(r=>predictions.map((p,j)=>({j,iou:overlap(r,p)}))
    .filter(e=>e.iou>=0.5).sort((a,b)=>b.iou-a.iou || a.j-b.j))
  // Exact pairs take priority, even when splitting one could yield two partials.
  const used=new Map(), fixed=new Set()
  for(const [i,edges] of options.entries()) {
    const edge=edges.find(e=>e.iou===1&&!used.has(e.j))
    if(edge) {
      fixed.add(i)
      used.set(edge.j,i)
    }
  }
  // Maximum cardinality for the remaining overlap graph, including nested subgroups.
  function place(i,seen) {
    for(const {j} of options[i]) {
      if(seen.has(j)) continue
      seen.add(j)
      const prev=used.get(j)
      if(prev===undefined || (!fixed.has(prev)&&place(prev,seen))) {
        used.set(j,i)
        return true
      }
    }
    return false
  }
  for(let i=0;i<refs.length;i++) if(!fixed.has(i)) place(i,new Set())
  const pairs=[...used].map(([j,i])=>({i,j,iou:overlap(refs[i],predictions[j])})).sort((a,b)=>a.i-b.i)
  const paired=new Set(used.values())
  const exact=fixed.size
  return {exact,partial:pairs.length-exact,
    precision:predictions.length?exact/predictions.length:null,
    recall:refs.length?exact/refs.length:null,
    pairs,unmatchedRefs:refs.map((_,i)=>i).filter(i=>!paired.has(i)),
    unmatchedPredictions:predictions.map((_,j)=>j).filter(j=>!used.has(j))}
}
