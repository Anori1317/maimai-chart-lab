import test from 'node:test'
import assert from 'node:assert/strict'
import { parseChart, stats, activeAt, slice } from '../src/timeline.mjs'
import { analyze } from '../src/patterns.mjs'
const chart = body=>parseChart('&inote_5=(120){4}'+body+'\nE')

test('negative first, blanks, comments, slot boundary and BPM change',()=>{
  const c=parseChart('&first=-0.25\r\n&inote_5=(120){8},1,|| ignore\r\n(60){4}2,3,\r\n&inote_6=(100)7,')
  assert.deepEqual(c.points.map(p=>[p.grid,p.line,p.sec]),[[2,2,0],[3,3,0.25],[4,3,1.25]])
  assert.equal(c.changes[1].bpm,60)
  assert.equal(parseChart('&inote_6=(120)34,',6).points[0].objects.length,2)
})
test('two independent heads, one shared pair, no duplicate press',()=>{
  const c=chart('1-4[8:1]*v6[4:1]/7p3[4:1],')
  assert.deepEqual(stats(c),{points:1,starCells:1,heads:2,sharedHeads:1,branches:3,holds:0,explicit:0})
  assert.equal(c.branches[0].headId,c.branches[1].headId)
  assert.notEqual(c.branches[0].headId,c.branches[2].headId)
})
test('explicit wait and movement survive BPM changes and cuts',()=>{
  const c=chart('1-4[1##2]/Ch[4:3],(60)3,4,')
  assert.deepEqual(activeAt(c,0.9).map(x=>x.phase),['waiting','holding'])
  assert.equal(activeAt(c,1)[0].phase,'moving')
  assert.equal(activeAt(c,1.5).length,1)
  assert.equal(activeAt(c,3).length,0)
  assert.deepEqual(slice(c,0,1).outgoing,slice(c,1,2).incoming)
  assert.equal(slice(c,0,0.5).points.length,1)
  assert.equal(slice(c,0.5,1).incoming[0].id,c.branches[0].id)
})
test('zero hold never locks a hand; unknown syntax fails with location',()=>{
  assert.equal(activeAt(chart('5h[1:0],'),0).length,0)
  assert.throws(()=>chart('1,,3-6[bad],'),/第 3 格/)
  assert.throws(()=>chart('2-6[1##2##3],'),/等待/)
  assert.throws(()=>parseChart('&inote_4=(120)3,'),/未找到/)
})
test('adjacent accented rolls can wrap the ring, isolated accents do not count',()=>{
  const r=analyze(chart('{16}8b,1,2,3b,2,1,'))
  assert.deepEqual(r[0].evidence.groups.map(g=>g.direction),[1,-1])
  assert.equal(analyze(chart('{16}8b,1,2,5,4b,3,2,')).length,0)
})
test('theme ignores extra taps but preserves anchor timing',()=>{
  const a='1-4[8:1],,2-5[8:1],,3-6[8:1],,'
  assert.equal(analyze(chart(a+a.replace(',,',',7,')))[0].evidence.added[0].note,'7')
  assert.equal(analyze(chart(a+a.replace(',,',',,,'))).length,0)
})
test('touch alternatives are hypotheses; interfering holds suppress ranking',()=>{
  const run='1<7[4:6],,B5,B4,,'
  const m=analyze(chart(run))[0]
  assert.equal(m.evidence.hands.options.length,3)
  assert.equal(analyze(chart(run.replace(',,','/7h[4:4],,')))[0].evidence.hands.options,undefined)
})
