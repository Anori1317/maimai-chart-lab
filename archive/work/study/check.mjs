import fs from 'node:fs'
import {parseChart} from '../../maimai-chart-lab/src/timeline.mjs'
const root='maimai-chart-lab'
const lines=fs.readFileSync(root+'/music/CHARTERS.md','utf8').split('\n').filter(l=>l.startsWith('| ')&&l.includes('| `{'))
let a=lines.map(l=>parseChart('&inote_5=(120)'+l.split('`')[1]+'\nE'))
console.log('examples',a.length, 'first 3',a.slice(0,3).map(c=>c.points.map(p=>p.beat)), 'branches',a.map(c=>c.branches.length))
for(const [i,c] of a.entries()){
if(c.points.some(p=>new Set(p.objects.map(o=>o.key)).size!==p.objects.length)) throw Error(lines[i])
}
if(a.length!==28) throw Error('count')
for(let n of ['README.md','ROADMAP.md','music/CHARTERS.md','music/SUPERVISION.md']) {
let f=root+'/'+n
if(!fs.existsSync(f))continue
for(let [,url] of fs.readFileSync(f,'utf8').matchAll(/\]\(([^)]+)\)/g)){
if(!/^https?:|^#/.test(url)&&!fs.existsSync(f.slice(0,f.lastIndexOf('/')+1)+url.split('#')[0]))throw Error('link '+url)
}
}
