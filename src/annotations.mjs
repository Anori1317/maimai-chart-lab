const names={主组:'main',子组:'part',重音:'accent'}
const labels={邻键往返:'tapTrill',同向绕键:'tapSweep',重复绝赞起组:'roll',
  双押绝赞交替:'accentCycle',单双绝赞交替:'alternating',重复单格:'singleCell'}
const split=s=>s?String(s).split('|').map(t=>t.trim()):[]
const id=(a,b)=>a+'-'+b
const pure=p=>p.objects.every(o=>o.type==='tap')
const marked=p=>p.objects.some(o=>o.break)

export function tapBlocks(chart) {
  const blocks=[]
  for(const p of chart.points) {
    if(!pure(p)) continue
    if(blocks.at(-1)?.at(-1).grid!==p.grid-1) blocks.push([])
    blocks.at(-1).push(p)
  }
  return blocks.filter(b=>b.some(marked))
}

// Validate the external evidence independently of the predictions.
export function readLabels(chart,rows) {
  const song=String(chart.meta.songId).padStart(6,'0'),slot=chart.meta.slot
  const ps=chart.points,index=new Map(ps.map((p,i)=>[p.grid,i]))
  const blocks=tapBlocks(chart)
  const remaining=new Set(blocks.map(a=>id(a[0].grid,a.at(-1).grid)))
  const parents=new Set(rows.filter(r=>r.层级==='主组').map(r=>id(+r.起格,+r.止格)))
  const seen=new Set(),refs=[],omitted=[],errors=[],warnings=[]
  for(const [i,r] of rows.entries()) {
    const grid=+r.起格,lastGrid=+r.止格,layer=names[r.层级],kind=labels[r.类别]
    const key=id(grid,lastGrid),identity=[r.层级,r.类别,key].join('/')
    const fail=message=>errors.push({row:i+1,span:identity,message})
    if(r.曲号!==song || +r.槽位!==slot) fail('曲号或槽位不符')
    if(seen.has(identity)) fail('重复记录')
    seen.add(identity)
    if(!index.has(grid)||!index.has(lastGrid)||grid>lastGrid) { fail('起止格无效'); continue }
    const cells=ps.slice(index.get(grid),index.get(lastGrid)+1)
    const first=cells[0],last=cells.at(-1)
    if(!cells.every(pure)) fail('跨过非点按')
    const line=first.line===last.line?String(first.line):id(first.line,last.line)
    if(r.原谱行!==line) fail('原谱行号不符')
    if(!String(r.起秒).trim()||!String(r.止秒).trim()||
       !(Math.abs(first.sec-r.起秒)<=1e-6 && Math.abs(last.sec-r.止秒)<=1e-6)) fail('首尾秒数不符')
    const raw=split(r.逐格原文)
    if(raw.length!==cells.length || raw.some((s,k)=>s!==cells[k].note)) fail('逐格原文不符')
    const marks=cells.filter(marked),accents=marks.map(p=>p.grid)
    if(split(r.重音格号).map(Number).join(',')!==accents.join(',')) fail('重音位置不符')
    if(r.层级==='原串') {
      if(!remaining.delete(key)) fail('原串重复或非最大范围')
      if(!['含规律','不成组','孤立绝赞','待核'].includes(r.类别)) fail('未知原串类别')
      continue
    }
    if(!layer) { fail('未知层级'); continue }
    const record={song,slot,layer,kind,grid,lastGrid,accents}
    if(layer==='part') {
      record.parentGrid=+r.父组起格
      record.parentLastGrid=+r.父组止格
      if(!parents.has(id(record.parentGrid,record.parentLastGrid)) ||
        grid<record.parentGrid||lastGrid>record.parentLastGrid) fail('父子范围不符')
    }
    if(!kind) {
      if(!['其他规律','待核'].includes(r.类别)) fail('未知类别')
      omitted.push({row:i+1,category:r.类别,layer,grid,lastGrid})
      continue
    }
    if(layer==='accent'){
      if(kind!=='alternating') fail('重音类别不符')
      const sizes=marks.map(p=>p.objects.length)
      if(sizes.some((s,k)=>k&&s===sizes[k-1])) warnings.push({grid,lastGrid,sizes,message:'相邻重音未逐次交替'})
    }
    refs.push(record)
  }
  for(const span of remaining) errors.push({span,message:'缺少原串'})
  return {song,slot,blocks:blocks.length,refs,omitted,errors,warnings}
}
