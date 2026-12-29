// Only accept text passed by the Python allowlist gate. No file paths.
import fs from 'node:fs'
import {parseChart,stats} from '../../src/timeline.mjs'
const projects=JSON.parse(fs.readFileSync(0,'utf8'))
const rows=[]
for(const {id,text} of projects) {
  for (const slot of [4,5,6]) {
    const item={id,slot}
    rows.push(item)
    const count=(text.match(new RegExp('^&inote_'+slot+'=','gmi'))||[]).length
    if(!count){item.status='missing';continue}
    try{
      if(count!==1) throw Error('duplicate slot')
      const c=parseChart(text,slot)
      if(c.meta.songId.padStart(6,'0')!==id) throw Error('id mismatch')
      const times=c.points.map(p=>p.sec)
      if(!times.every((x,i)=>Number.isFinite(x)&&(!i||x>times[i-1]))) throw Error('clock')
      if(!c.branches.every(b=>b.end>=b.start&&b.start>=b.at)||
          !c.holds.every(h=>h.release>=h.at)) throw Error('negative duration')
      const end=Math.max(times.at(-1),...c.branches.map(b=>b.end),...c.holds.map(h=>h.release))
      if(!Number.isFinite(end))throw Error('end')
      Object.assign(item,{status:'ok',level:c.meta.level,designer:c.meta.designer,
        offset:c.meta.first,first:times[0],last:times.at(-1),end,...stats(c),
        bpmSteps:c.changes.map(x=>[x.sec,x.bpm]),times})
    }catch(e){item.status='error';item.reason=e.message.slice(0,150)}
  }
}
process.stdout.write(JSON.stringify(rows))
