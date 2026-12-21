import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { parseChart } from '../src/timeline.mjs'
import { analyze } from '../src/patterns.mjs'

// Former V2 through V5 blind songs are now regression inputs.
const charts=process.env.CHARTS_DIR
const index=process.env.EVENTS_JSONL
const samples=['000571:5','000746:5','000812:5','000812:6','000825:5','000825:6','000833:5','000833:6',
  '011457:5','011554:5','011661:5','011662:5','011663:5','011663:6','011753:5','011810:5','012025:5']
const read=file=>fs.readFileSync(file,'utf8').replace(/^\uFEFF/,'')
test('local development charts • exact event comparison and paired difficulties',
  {skip:!charts || !index},()=>{
    const reports=new Map()
    for(const row of read(index).trim().split(/\r?\n/)){
      const ref=JSON.parse(row)
      const key=ref.project.slice(0,6)+':'+ref.slot
      if(!samples.includes(key)) continue
      assert.ok(!reports.has(key),'duplicate '+key)
      assert.equal(ref.timing,true)
      assert.equal(path.basename(ref.project),ref.project)
      const c=parseChart(read(path.join(charts,ref.project,'maidata.txt')),Number(ref.slot))
      assert.equal(c.meta.title,ref.title)
      assert.equal(c.points.length,ref.points.length,key)
      for(const [i,p] of c.points.entries()) {
        const q=ref.points[i]
        assert.deepEqual([p.note,p.grid,p.div,p.bpm],[q.note,q.grid,q.div,q.bpm],key+' #'+i)
        assert.ok(Math.abs(p.sec-q.sec)<0.000001,key+' #'+i)
      }
      reports.set(key,analyze(c))
    }
    assert.deepEqual([...reports.keys()].sort(),samples)
    const arcs=reports.get('011457:5').filter(m=>m.kind==='arcTouch')
    assert.equal(arcs.length,4)
    assert.equal(arcs.at(-1).evidence.branches.length,2)
    assert.equal(arcs.at(-1).evidence.endpoints.options,undefined)
    const firstRoll=key=>reports.get(key).find(m=>m.kind==='roll').evidence.groups.map(g=>g.keys.join(''))
    assert.deepEqual(firstRoll('011663:5'),['8765','8765','8765'])
    assert.deepEqual(firstRoll('011663:6'),['8765','7654','6543'])
    for(const [key,trills,sweeps,mid] of [['011753:5',2,0,2],['012025:5',2,3,8]]) {
      const matches=reports.get(key)
      // V2 reference covers only blocks starting with an accent.
      const taps=matches.filter(m=>['tapSweep','tapTrill'].includes(m.kind))
      const first=taps.filter(m=>m.evidence.firstBreak===m.evidence.block[0])
      assert.equal(first.filter(m=>m.kind==='tapTrill').length,trills)
      assert.equal(first.filter(m=>m.kind==='tapSweep').length,sweeps)
      assert.equal(taps.length-first.length,mid)
      assert.equal(matches.filter(m=>m.kind==='roll').length,0)
    }
    for(const [key,n,parallel=0,spaced=0] of [
      ['000571:5',0],['011661:5',4],['011662:5',9],
      ['000812:5',4,1],['000812:6',9,1],['000833:5',2],['000833:6',7,1],
      ['000746:5',4,3,1],['011554:5',7],['011810:5',4]]) {
      const groups=reports.get(key).filter(m=>['tapPhrase','tapSweep','tapTrill','accentCycle','roll','accentRepeat'].includes(m.kind))
      assert.equal(groups.filter(m=>m.evidence.parallel).length,parallel,key)
      assert.equal(groups.filter(m=>m.kind==='accentRepeat').length,spaced,key)
      assert.equal(groups.length,n+parallel+spaced,key)
      for(let i=1;i<groups.length;i++) assert.ok(groups[i-1].lastGrid<groups[i].grid)
      for(const m of groups){
        const plan=m.evidence.hands
        if(!plan.options){ assert.match(plan.pending,/轨迹|冲突|未能分配|仅支持/); continue }
        for(const o of plan.options){
          assert.equal(o.byGrid[0].grid,m.grid)
          assert.equal(o.byGrid.at(-1).grid,m.lastGrid)
          for(const g of o.byGrid) assert.match(g.hands,/^(L|R|LR|RL)$/)
        }
      }
    }
  })
