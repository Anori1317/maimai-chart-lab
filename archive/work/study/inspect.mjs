import {parseChart} from '../../maimai-chart-lab/src/timeline.mjs'
import fs from 'node:fs'
import path from 'node:path'
let cases=JSON.parse(fs.readFileSync('work/features/cases.json','utf8'))
const ids=JSON.parse(fs.readFileSync('maimai-chart-lab/music/cohort.json','utf8')).flat()
const {sealed}=JSON.parse(fs.readFileSync('maimai-chart-lab/protocols/v7-split.json','utf8'))
for(let [id,windows] of Object.entries({'011102':[[70.2,75.001]],'011235':[[33.19,33.84],[71.16,72.14]],'011302':[[33.62,34.83]],'011311':[[68.53,70.53]],'011379':[[6.02,8.45],[87.43,89.85],[37.53,38.65],[68.1,70.2],[118.19,120.1]],'011661':[[75.87,79.29]]})) {
if(!ids.includes(id)||sealed.includes(id)) throw Error('cohort')
let r=cases.find(r=>r.id===id&&r.slot===5)
let c=parseChart(fs.readFileSync(path.join(process.argv[2],r.folder,'maidata.txt'),'utf8'),5)
if(c.meta.songId.padStart(6,'0')!==id) throw Error('ID')
for(let [a,b] of windows){
let p=c.points.filter(p=>p.sec>=a-1e-5&&p.sec<b+1e-5)
console.log(c.meta.title,a,p.length,p.slice(0,14).map(p=>p.sec.toFixed(3)+'='+p.note).join(' '),p.at(-1)?.sec.toFixed(3))
console.log(c.branches.filter(s=>s.at>=a-1e-5&&s.at<b).slice(0,5).map(s=>s.from+'→'+s.to+'@'+s.start.toFixed(3)+'–'+s.end.toFixed(3)).join(' '),c.holds.filter(s=>s.at>=a-1e-5&&s.at<b).slice(0,4).map(s=>s.key+'!'+s.release.toFixed(3)).join(' '))}}
