import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {parseChart,stats,activeAt} from '../src/timeline.mjs'
import {analyze,inspectTaps} from '../src/patterns.mjs'

const file=process.env.SOLIPS_CHART, ref=process.env.SOLIPS_INDEX
const read=f=>fs.readFileSync(f,'utf8')
test('sølips MASTER • lifecycle and six regression cases',{skip:!file},()=>{
  const c=parseChart(read(file))
  assert.equal(c.meta.title,'sølips')
  assert.deepEqual(stats(c),{points:700,starCells:105,heads:111,sharedHeads:9,branches:120,holds:100,explicit:5})
  assert.deepEqual(c.changes.map(x=>x.bpm),[199,99.5,132.667,199,49.75])
  const patterns=analyze(c)
  const find=(kind,t)=>patterns.find(x=>x.kind===kind && Math.abs(x.from-t)<0.001).evidence
  const theme=find('theme',87.437)
  assert.equal(theme.reference[0].sec.toFixed(3),'6.030')
  assert.deepEqual(theme.added.map(x=>x.note),['6','7','8h[2:1]'])
  const run=find('waitRun',37.538).heads
  assert.deepEqual(run.flatMap(h=>h.branches.map(b=>b.start.toFixed(3))),['37.990','38.090','38.191','38.191'])
  const rolls=patterns.filter(x=>x.kind==='roll' && x.from>=57.889 && x.from<65.126)
  assert.equal(rolls.length,6)
  assert.equal(rolls.flatMap(x=>x.evidence.groups).length,18)
  const focus=inspectTaps(c,'336-463')
  assert.deepEqual([focus.count,focus.objects],[97,106])
  assert.deepEqual(focus.hands.excluded,[334])
  assert.equal(focus.hands.options.length,3)
  for(const o of focus.hands.options) {
    assert.equal(o.byGrid.length,97)
    assert.equal(o.order.length,106)
  }
  for (const [lo,hi,n] of [[43,48,97],[93,100,51]]) {
    const ps=c.points.filter(p=>p.measure>=lo && p.measure<=hi)
    assert.equal(ps.length,n)
    assert.ok(ps.every(p=>p.objects.every(h=>!h.branches)))
  }
  const arc=find('arcTouch',68.141)
  assert.equal(arc.touches.length,8)
  assert.equal(arc.hands.options.length,3)
  assert.equal(activeAt(c,74)[0].id,arc.branch.id)
  assert.equal(find('holdTouch',123.618).multiTouch.length,4)
  const last=find('delayed',138.693)
  assert.deepEqual([last.branch.start,last.launchHolds[0].release,last.branch.end].map(t=>t.toFixed(3)),['143.518','143.593','143.668'])
})
test('all indexed points and branch times',{skip:!file||!ref},()=>{
  const c=parseChart(read(file))
  const d=JSON.parse(read(ref)).find(x=>x.title===c.meta.title && Number(x.slot)===5)
  assert.equal(c.points.length,d.points.length)
  assert.equal(c.branches.length,d.slides.length)
  for (const [i,p] of c.points.entries()) {
    const q=d.points[i]
    assert.deepEqual([p.grid,p.note,p.div,p.bpm],[q.grid,q.note,q.div,q.bpm])
    assert.ok(Math.abs(p.sec-q.sec)<0.000001,'grid '+p.grid)
  }
  for (const [i,b] of c.branches.entries()) {
    const s=d.slides[i]
    assert.ok(Math.abs(b.at-s.head)<0.000001 && Math.abs(b.start-s.st)<=0.000501 &&
      Math.abs(b.end-s.end)<=0.000501, b.id)
  }
})
