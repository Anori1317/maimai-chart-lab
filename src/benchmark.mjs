// Blind evaluation is read-only with respect to the model and annotations.
// A frozen snapshot can be supplied to guard against later rule changes.
import fs from 'node:fs'
import path from 'node:path'
import {parseChart} from './timeline.mjs'
import {analyze} from './patterns.mjs'
import {tapLayers} from './layers.mjs'
import {scoreLayers} from './score.mjs'
import {readLabels} from './annotations.mjs'

const [charts,reference,destination,baseline]=process.argv.slice(2)
if(!destination) throw Error('用法：node src/benchmark.mjs <谱库目录> <标注数组.json> <新结果.json> [冻结目录或 --baseline]')
const frozen=baseline==='--baseline'?null:baseline
const read=file=>fs.readFileSync(file,'utf8').replace(/^\uFEFF/,'')
const {blind,development,sealed}=JSON.parse(read(new URL('../protocols/v7-split.json',import.meta.url)))
const all=[...blind,...development,...sealed]
if(new Set(all).size!==all.length || all.some(id=>!/^\d{6}$/.test(id))) throw Error('分组重复或曲号格式错误')
const labels=JSON.parse(read(reference))
if(!Array.isArray(labels) || labels.some(r=>!blind.includes(r.曲号)||r.槽位!=='5'))
  throw Error('标注含盲测范围以外的曲目、难度或格式不符')
const sources=fs.readdirSync(charts)
const reports=[],refs=[],predictions=[]
for(const id of blind){
  const folders=sources.filter(s=>s.startsWith(id+' '))
  if(folders.length!==1) throw Error(id+' 需要唯一谱面目录')
  const chart=parseChart(read(path.join(charts,folders[0],'maidata.txt')),5)
  const rows=labels.filter(r=>r.曲号===id)
  if(!rows.length||String(chart.meta.songId).padStart(6,'0')!==id) throw Error(id+' 谱面或标注缺失')
  const validated=readLabels(chart,rows)
  if(validated.errors.length) throw Error(id+' '+JSON.stringify(validated.errors))
  const layers=tapLayers(chart,analyze(chart,{extended:!baseline}))
  if(frozen){
    const snapshot=JSON.parse(read(path.join(frozen,id+'.json')))
    if(snapshot.summary.id!==id || snapshot.summary.base!=='279085e' ||
       JSON.stringify(snapshot.points)!==JSON.stringify(chart.points) ||
       JSON.stringify(snapshot.layers)!==JSON.stringify(layers)) throw Error(id+' 与冻结版本不同')
  }
  const comparable=layers.filter(r=>r.kind!=='motif')
  const results=scoreLayers(validated.refs,comparable)
  refs.push(...validated.refs)
  predictions.push(...comparable)
  reports.push({id,points:chart.points.length,blocks:validated.blocks,rows:rows.length,
    omitted:validated.omitted,warnings:validated.warnings,unscored:layers.filter(r=>r.kind==='motif'),results})
}
const summary=Object.fromEntries(Object.entries(scoreLayers(refs,predictions)).map(([layer,r])=>[layer,{
  reference:r.reference.length,predicted:r.predicted.length,exact:r.exact,partial:r.partial,
  precision:r.precision,recall:r.recall,missed:r.unmatchedRefs.length,extra:r.unmatchedPredictions.length
}]))
const totals={rows:labels.length}
for(const key of ['points','blocks','omitted','warnings','unscored']){
  totals[key]=reports.reduce((sum,r)=>sum+(r[key].length??r[key]),0)
}
fs.writeFileSync(destination,JSON.stringify({extended:!baseline,frozen:frozen?'279085e':null,totals,summary,reports},null,2),{flag:'wx'})
console.log(JSON.stringify({totals,summary}))
