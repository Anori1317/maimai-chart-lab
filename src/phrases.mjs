// Infer a repeated phrase before committing to local tap windows.
// Every nonempty cell must be explained. Rests may separate pulses, never
// an intervening touch/hold/slide. Keys are circular; accents are independent.
const pure=p=>p.objects.every(o=>o.type==='tap')
const accent=p=>p.objects.some(o=>o.break)
const key=p=>p.objects.length===1?Number(p.objects[0].key):0
const same=(a,b)=>Math.abs(a-b)<1e-6
const regular=a=>a.every((p,i)=>i<2 || same(p.sec-a[i-1].sec,a[1].sec-a[0].sec))
const range=(a,kind,extra={})=>({kind,grid:a[0].grid,lastGrid:a.at(-1).grid,...extra})

function direction(keys) {
  if(keys.length<2 || keys.includes(0)) return 0
  const d=(keys[1]-keys[0]+8)%8
  if(d!==1 && d!==7) return 0
  return keys.every((k,i)=>!i || (k-keys[i-1]+8)%8===d)?(d===1?1:-1):0
}

// Shortest complete unit, without dropping the last note of a partial repeat.
function repetition(keys) {
  for(let n=2;n*2<=keys.length;n++){
    if(keys.length%n===0 && keys.every((k,i)=>k===keys[i%n])) return n
  }
  return 0
}

function sweep(a) {
  if(a.length<4 || a.slice(1).some(p=>!key(p))) return
  for(const head of a[0].objects){
    if(!key(a[0]) && !head.break) continue
    const keys=[Number(head.key),...a.slice(1).map(key)]
    const period=repetition(keys)||keys.length
    const d=direction(keys.slice(0,period))
    if(d && period>=4) return range(a,'tapSweep',{direction:d,period,repeats:keys.length/period})
  }
}

// Variable tempo or division: several independent accent-led runs support a
// phrase even when the distance between two presses spans empty grid cells.
function anchored(a) {
  if(!accent(a[0])) return
  const starts=a.flatMap((p,i)=>accent(p)?[i]:[])
  if(starts.length<3 || starts.length*4>a.length) return
  const groups=starts.map((i,n)=>sweep(a.slice(i,starts[n+1])))
  if(groups.some(g=>!g)) return
  if(!groups.some(g=>g.repeats>1) && regular(a) &&
    a.every((p,i)=>!i || p.grid===a[i-1].grid+1)) return
  return {type:'anchors',groups}
}

// Search the actual divisors of a uniform phrase for both continuous motion
// and short repeated motifs occupying the same number of pulses.
function metrical(a) {
  if(!a.every(key) || !regular(a)) return
  for(let width=6;width*3<=a.length;width++){
    if(a.length%width) continue
    const groups=[]
    for(let start=0;start<a.length;start+=width){
      const chunk=a.slice(start,start+width),keys=chunk.map(key)
      const d=direction(keys)
      if(d) groups.push(range(chunk,'tapSweep',{direction:d}))
      else {
        const period=repetition(keys)
        if(period<3 || !direction(keys.slice(0,period))) break
        groups.push(range(chunk,'motif',{period,repeats:width/period}))
      }
    }
    if(groups.length*width===a.length && groups.some(g=>g.kind==='tapSweep') &&
       groups.some(g=>g.kind==='motif')) return {type:'metrical',groups,width}
  }
}

function markedRuns(a) {
  if(!regular(a) || !a.every(p=>p.objects.every(o=>o.break))) return
  const keys=a.map(key)
  if(keys.every(Boolean)){
    if(direction(keys)) return {type:'sweep',direction:direction(keys)}
    // A repeated non-neighbor pair is a rhythm, not an adjacent trill.
    if(keys.length>=6 && repetition(keys)===2 && keys[0]!==keys[1] && !direction(keys.slice(0,2))){
      const groups=[]
      for(let i=0;i<a.length;i+=2) groups.push(range(a.slice(i,i+2),'motif',{period:2}))
      return {type:'alternatingPair',groups}
    }
  }
  const runs=[]
  for(const p of a){
    const signature=p.objects.map(o=>o.raw).sort().join('/')
    if(runs.at(-1)?.signature!==signature) runs.push({signature,cells:[]})
    runs.at(-1).cells.push(p)
  }
  if(runs.length>=2 && runs.every(r=>r.cells.length>=3))
    return {type:'repeatedCell',groups:runs.map(r=>range(r.cells,'singleCell',{repeats:r.cells.length}))}
}

// A repeating unit may end inside a longer tap stream. Infer its width from
// successive accents and require three complete, equally spaced units.
function repeatedUnits(ps,i) {
  const first=ps[i]
  if(!pure(first)||!accent(first)) return
  let width=1
  while(i+width<ps.length && pure(ps[i+width]) && !accent(ps[i+width])) width++
  if(width<3 || i+3*width>ps.length) return
  const dt=ps[i+1].sec-first.sec
  if(dt>0.2+1e-7) return
  let style
  const groups=[]
  for(let k=i;k+width<=ps.length;k+=width){
    const unit=ps.slice(k,k+width)
    if(!unit[0].objects.every(o=>o.break) || unit.slice(1).some(accent) ||
      unit.some((p,n)=>!pure(p) || p.grid!==first.grid+k-i+n ||
        !same(p.sec-first.sec,(k-i+n)*dt) ||
        (k+n>i && p.beat-ps[k+n-1].beat>0.5+1e-7))) break
    const keys=unit.map(key)
    let shape,details
    if(keys[0] && keys.every(x=>x===keys[0])){
      shape='jack'
      details=range(unit,'singleCell',{repeats:width})
    } else if(keys.every(Boolean) && width%2===0 && keys[0]!==keys[1] &&
      keys.every((x,n)=>x===keys[n%2])){
      const distance=Math.abs(keys[1]-keys[0])
      shape='pair'+Math.min(distance,8-distance)
      details=range(unit,'motif',{period:2,repeats:width/2})
    } else if(unit[0].objects.length===2 && keys[1] && keys.slice(1).every(x=>x===keys[1])){
      const distance=Math.abs(+unit[0].objects[0].key-Number(unit[0].objects[1].key))
      shape='chord'+Math.min(distance,8-distance)
      details=range(unit,'motif',{onset:unit[0].objects.map(o=>o.key),repeatedKey:keys[1]})
    } else break
    if(style && style!==shape) break
    style=shape
    groups.push(details)
  }
  if(groups.length<3) return
  const j=i+groups.length*width-1,next=ps[j+1]
  if(next && pure(next) && !accent(next) && next.grid===ps[j].grid+1 && same(next.sec-ps[j].sec,dt)) return
  return {i,j,type:'repeatedUnits',groups,width}
}

export function phrases(ps,{extended=true}={}) {
  const results=[]
  for(let i=0;i<ps.length;){
    if(!pure(ps[i])) {i++;continue}
    let j=i
    while(j+1<ps.length && pure(ps[j+1]) && ps[j+1].beat-ps[j].beat<=0.5+1e-7 &&
      ps[j+1].sec-ps[j].sec<=0.2+1e-7) j++
    const a=ps.slice(i,j+1)
    if(a.length>=4 && a.some(accent)){
      const candidate=markedRuns(a) || anchored(a) || metrical(a)
      if(candidate) results.push({i,j,...candidate})
    }
    i=j+1
  }
  if(extended) for(let i=0;i<ps.length;i++){
    const candidate=repeatedUnits(ps,i)
    if(!candidate || results.some(r=>r.i<=candidate.j && r.j>=i)) continue
    results.push(candidate)
    i=candidate.j
  }
  return results
}
