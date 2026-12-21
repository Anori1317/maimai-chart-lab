import fs from 'node:fs'
import path from 'node:path'
import {parseChart,stats} from './timeline.mjs'
import {analyze,inspectTaps} from './patterns.mjs'
import {tapLayers} from './layers.mjs'
import {textures} from './texture.mjs'

const [source, destination, slot='5',range]=process.argv.slice(2)
if (!source || !destination) throw new Error('用法：node src/cli.mjs <maidata.txt> <新目录> [难度槽] [起格-止格]')
const chart=parseChart(fs.readFileSync(source,'utf8'),Number(slot))
const focus=range?inspectTaps(chart,range):null
const matches=analyze(chart)
const layers=tapLayers(chart,matches)
const countsByLayer=Object.fromEntries(['main','part','accent'].map(k=>[k,layers.filter(r=>r.layer===k).length]))
const extra=textures(chart)
const textureCounts={}
for(const {kind} of extra) textureCounts[kind]=(textureCounts[kind]??0)+1
const summary={meta:chart.meta,counts:stats(chart),changes:chart.changes,patterns:matches.length,countsByLayer,textureCounts}
const folder=path.resolve(destination)
const names=['summary.json','points.jsonl','patterns.jsonl','review.html','layers.jsonl','textures.jsonl']
if (names.some(name=>fs.existsSync(path.join(folder,name))))
  throw new Error('目录已有分析文件，请改用新目录，避免覆盖')
const rows=items=>items.map(x=>JSON.stringify(x)).join('\n')+(items.length?'\n':'')
const track=path.join(path.dirname(path.resolve(source)),'track.mp3')
const rel=path.relative(folder,track)
const audio=fs.existsSync(track)&&!path.isAbsolute(rel)?rel.split(path.sep).map(encodeURIComponent).join('/'):''
const data=JSON.stringify({summary,matches,points:chart.points,audio,focus,layers,extra}).replaceAll('<','\\u003c')
const html=fs.readFileSync(new URL('./review.html',import.meta.url),'utf8').replace('/*DATA*/',()=>data)
fs.mkdirSync(folder,{recursive:true})
const contents=[JSON.stringify(summary,null,2),rows(chart.points),rows(matches.map(m=>({meta:chart.meta,...m}))),html,rows(layers),
  rows(extra.map(m=>({meta:chart.meta,...m})))]
names.forEach((name,i)=>fs.writeFileSync(path.join(folder,name),contents[i],{flag:'wx'}))
console.log(JSON.stringify(summary,null,2))
