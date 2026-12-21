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
    '2b,3,,4,5','2b,3,B1,4,5','3,4,5,6,7','1b,2,3/4,5','5b,4,3/7,2,1'])
    assert.deepEqual(spans(input),[],input)
})
test('a repeated accent roll owns its boundary and cannot be counted twice',()=>{
  assert.deepEqual(spans('1b,2,3,4,8b,7,6,5'),[['roll',1,8]])
  assert.deepEqual(spans('3b,4,3,4,3b,2,1,7b,6,5'),[['tapTrill',1,4],['roll',5,10]])
})
test('first accent can be inside the block or after the entire motif',()=>{
  assert.deepEqual(spans('3,4b,5,6,7'),[['tapSweep',2,5]])
  const [m]=patterns('2,3,2,3,5b/8b')
  assert.deepEqual([m.kind,m.grid,m.lastGrid,m.evidence.firstBreak],['tapTrill',1,4,5])
  assert.deepEqual(spans('2,3,2,3,,5b'),[])
  assert.deepEqual(spans('5,6,7,8,{4}1b,1'),[['tapSweep',1,5]])
  assert.deepEqual(spans('5,6,7,8,1b,{4}1'),[['tapSweep',1,4]])
})
test('paired sweeps require four complete adjacent pairs in time',()=>{
  const [m]=patterns('6b,6,7,7,8,8,1,1,2')
  assert.deepEqual([m.kind,m.grid,m.lastGrid,m.evidence.strikes],['tapSweep',1,8,2])
  assert.deepEqual(spans('5b,5,4,4,3,3,2,2'),[['tapSweep',1,8]])
  assert.deepEqual(spans('1b,1,2,2,3,3,4'),[])
  assert.deepEqual(spans('1b,1,2,2,3,3,{8}4,4'),[])
})
test('alternating chord accents keep both keys regardless of slash order',()=>{
  const [m]=patterns('1b/4,4b/1,4/1b,1/4b')
  assert.equal(m.kind,'accentCycle')
  assert.deepEqual(m.evidence.cells.map(p=>p.breaks),[['1'],['4'],['1'],['4']])
  assert.deepEqual(spans('1b/4,1/4b,1b/4,1/5b'),[])
  assert.deepEqual(spans('1b/4,1/4b,1/4b,1b/4'),[])
  assert.deepEqual(spans('1b/4,1/4b,{32}1b/4,1/4b'),[])
})
test('a following motif owns its own onset and keeps the separator distinct',()=>{
  assert.deepEqual(spans('1,2,3,4,5b/8,8b/5,5b/8,8b/5'),
    [['tapSweep',1,4],['accentCycle',5,8]])
  assert.deepEqual(spans('1,2,3,4,5/8,7,6,5,4,1b'),[['tapSweep',1,4],['tapSweep',6,9]])
})
test('rotating both keys wraps without assigning the written lanes to hands',()=>{
  const [m]=patterns('3/7,4/8,1b/5b')
  assert.equal(m.evidence.parallel,true)
  assert.equal(m.evidence.direction,1)
  assert.deepEqual(spans('4b/8,3b/7,2b/6'),[['tapSweep',1,3]])
  assert.deepEqual(spans('4b/8,3b/7,2b/8'),[])
  assert.deepEqual(spans('4b/8,{32}3b/7,2b/6'),[])
})
test('uniform repeated strikes can shift accent at a key boundary',()=>{
  const [m]=patterns('2b,2,2,1,1,1,8b,8,8,7,7,7,6b')
  assert.deepEqual([m.grid,m.lastGrid,m.evidence.strikes],[1,12,3])
  assert.deepEqual(spans('2b,2,2,1,1,8,8,8,7,7,7'),[])
  assert.deepEqual(spans('5,6,7,8b'),[['tapSweep',1,4]])
})
test('spaced accents require distinct isolated blocks and an identical marked chord',()=>{
  assert.deepEqual(spans('2b/6,,6/2b,,2b/6'),[['accentRepeat',1,5]])
  for(const notes of ['2b/6,,6b/2,,2b/6','3b,,3b,,,3b','4b,4b,4b','4b,,4b,,4b,1',
    '4b,,4b,1,4b','4b,,4b,B3,4b','4b,,4b,,4bx']) assert.deepEqual(spans(notes),[],notes)
})
test('roll anchor follows the motif regardless of chord order, keeping both objects',()=>{
  for(const first of ['7b/3b','3b/7b']){
    const [m]=patterns(first+',4,5,2b,3,4,1b/5b,6,7,8b')
    assert.equal(m.kind,'roll')
    assert.deepEqual(m.evidence.groups[0].keys,['3','4','5'])
    assert.deepEqual(m.evidence.groups[0].onset,first.split('/'))
    assert.equal(m.lastGrid,9)
    assert.deepEqual(m.evidence.alternation.marks.map(t=>t.grid),[1,4,7,10])
    assert.equal(m.evidence.groups[2].lastGrid,9)
  }
})
