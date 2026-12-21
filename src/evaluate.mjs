import fs from 'node:fs'
import {parseChart} from './timeline.mjs'
import {analyze} from './patterns.mjs'
import {tapLayers} from './layers.mjs'
import {scoreLayers} from './score.mjs'
import {readLabels} from './annotations.mjs'

const [file,reference,destination,slot='5']=process.argv.slice(2)
if(!file || !reference || !destination)
  throw Error('用法：node src/evaluate.mjs <maidata.txt> <标注数组.json> <新结果.json> [难度槽]')
const read=path=>fs.readFileSync(path,'utf8').replace(/^\uFEFF/,'')
const chart=parseChart(read(file),Number(slot))
const song=chart.meta.songId.padStart(6,'0')
const rows=JSON.parse(read(reference)).filter(r=>r.曲号===song && r.槽位===slot)
if(!rows.length) throw Error('未找到本曲、此难度的标注。请保留六位曲号和字符串槽位。')
const validated=readLabels(chart,rows)
if(validated.errors.length) throw Error(JSON.stringify(validated.errors))
const layers=tapLayers(chart,analyze(chart))
// Repeated short shapes do not have a dedicated category in the V5 protocol.
const unscored=layers.filter(r=>r.kind==='motif')
const results=scoreLayers(validated.refs,layers.filter(r=>r.kind!=='motif'))
const summary=Object.fromEntries(Object.entries(results).map(([k,v])=>[k,{
  targets:v.reference.length,predicted:v.predicted.length,exact:v.exact,partial:v.partial,
  precision:v.precision,recall:v.recall}]))
const report={song,slot,rows:rows.length,blocks:validated.blocks,summary,results,
  warnings:validated.warnings,omitted:validated.omitted,unscored}
fs.writeFileSync(destination,JSON.stringify(report,null,2),{flag:'wx'})
console.log(JSON.stringify({song,summary,warnings:report.warnings}))
