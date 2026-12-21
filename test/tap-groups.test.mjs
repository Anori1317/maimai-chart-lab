import test from 'node:test'
import assert from 'node:assert/strict'
import { parseChart } from '../src/timeline.mjs'
import { analyze } from '../src/patterns.mjs'

const patterns=body=>analyze(parseChart('&inote_5=(150){16}'+body+',\nE'))
const spans=body=>patterns(body).map(m=>[m.kind,m.grid,m.lastGrid])

test('accent block and equal-time alternating subgroup have different boundaries',()=>{
  const [m]=patterns('4b/6b,{32}8,1,8,1,5')
  assert.deepEqual([m.kind,m.grid,m.lastGrid],['tapTrill',2,5])
  assert.deepEqual(m.evidence.block,[1,6])
  assert.ok(Math.abs(m.evidence.interval-0.05)<1e-6)
  assert.equal(m.prior.note,'4b/6b')
  assert.equal(m.next.note,'5')
})
test('sweep wraps both ways and preserves unordered simultaneous keys',()=>{
  const [m]=patterns('3b,2,8/1,7,6,2/5,4')
  assert.deepEqual([m.kind,m.grid,m.lastGrid,m.evidence.direction],['tapSweep',1,6,-1])
  assert.deepEqual(m.evidence.cells.map(c=>c.keys),[['3'],['2'],['8','1'],['7'],['6'],['2','5']])
  assert.deepEqual(spans('7b,8,1,2,3'),[['tapSweep',1,5]])
})
test('actual seconds control matching across tempo and division changes',()=>{
  assert.deepEqual(spans('6b,5,(75){32}6,5'),[['tapTrill',1,4]])
  assert.deepEqual(spans('6b,5,(75)6,5'),[])
})
test('avoid accidental runs and choosing a hand from a starting chord',()=>{
  for(const input of ['1b','2b,3,2','5b,5,5,5','1b,3,1,3','3b/7b,8,1,2',
    '2b,3,,4,5','2b,3,B1,4,5','3,4b,5,6,7','1b,2,3/4,5','5b,4,3/7,2,1'])
    assert.deepEqual(spans(input),[],input)
})
test('a repeated accent roll owns its boundary and cannot be counted twice',()=>{
  assert.deepEqual(spans('1b,2,3,4,8b,7,6,5'),[['roll',1,8]])
  assert.deepEqual(spans('3b,4,3,4,3b,2,1,7b,6,5'),[['tapTrill',1,4],['roll',5,10]])
})
