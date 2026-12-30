import fs from 'node:fs'
import {parseChart} from '../../src/timeline.mjs'
const c=parseChart(fs.readFileSync(process.argv[2],'utf8'),5)
if(!c.points.every(p=>p.objects.length===1 && p.objects[0].type==='tap' && /^[1-8]$/.test(p.note)))throw Error('not single TAP')
process.stdout.write(JSON.stringify(c.points.map(p=>[p.sec,Number(p.note)])))
