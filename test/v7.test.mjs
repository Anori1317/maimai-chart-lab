import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import {parseChart} from '../src/timeline.mjs'
import {analyze} from '../src/patterns.mjs'
import {textures} from '../src/texture.mjs'
import {tapBlocks} from '../src/annotations.mjs'
import {tapLayers} from '../src/layers.mjs'

const read=file=>fs.readFileSync(file,'utf8').replace(/^\uFEFF/,'')
const {blind,development,sealed}=JSON.parse(read(new URL('../protocols/v7-split.json',import.meta.url)))
const {CHARTS_DIR:charts,EVENTS_JSONL:index}=process.env

test('V7 songs stay disjoint across all splits and earlier studies',()=>{
  const past=['000571','000746','000812','000825','000833','011379','011457',
    '011554','011661','011662','011663','011753','011810','012025']
  assert.deepEqual([blind.length,development.length,sealed.length],[10,10,5])
  assert.equal(new Set([...past,...blind,...development,...sealed]).size,39)
})

test('V7 development and blind timelines and frozen layer counts', {skip:!charts||!index},()=>{
  const wanted=[...blind,...development]
  const seen=new Set()
  let points=0,blocks=0,main=0,part=0,accent=0,expanded=0
  for(const line of read(index).trim().split(/\r?\n/)){
    if(!wanted.some(id=>line.includes(id+' '))) continue
    const ref=JSON.parse(line),id=ref.project.slice(0,6)
    if(ref.slot!=='5'||!wanted.includes(id)) continue
    assert.equal(path.basename(ref.project),ref.project)
    assert.ok(!seen.has(id))
    seen.add(id)
    const c=parseChart(read(path.join(charts,ref.project,'maidata.txt')),5)
    assert.equal(String(c.meta.songId).padStart(6,'0'),id)
    assert.equal(c.points.length,ref.points.length)
    for(const [i,p] of c.points.entries()){
      const q=ref.points[i]
      assert.deepEqual([p.grid,p.note,p.div,p.bpm],[q.grid,q.note,q.div,q.bpm],id)
      assert.ok(Math.abs(p.sec-q.sec)<1e-6,id+' '+p.grid)
    }
    const matches=analyze(c,{extended:false})
    const revised=analyze(c)
    const added=revised.filter(m=>m.evidence.type==='repeatedUnits')
    if(development.includes(id)) assert.equal(added.length,0)
    expanded+=added.length
    const extra=textures(c)
    assert.ok(extra.every(t=>t.evidence.cells.length>0&&t.from<t.to&&t.grid<=t.lastGrid))
    assert.deepEqual(JSON.parse(JSON.stringify(extra)),extra)
    if(!blind.includes(id)) continue
    points+=c.points.length
    blocks+=tapBlocks(c).length
    for(const r of tapLayers(c,matches)){
      if(r.layer==='main') main++
      if(r.layer==='part') part++
      if(r.layer==='accent') accent++
    }
  }
  assert.deepEqual([...seen].sort(),wanted.sort())
  assert.equal(expanded,4)
  assert.deepEqual({points,blocks,main,part,accent},{points:7949,blocks:216,main:73,part:4,accent:0})
})
