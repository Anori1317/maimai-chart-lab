import test from 'node:test'
import assert from 'node:assert/strict'
import {scoreSpans} from '../src/score.mjs'

const span=(grid,lastGrid,kind='tapTrill',song='000001',slot=5)=>({grid,lastGrid,kind,song,slot})

test('inclusive half overlap is diagnostic only, exact matches are locked',()=>{
  const r=scoreSpans([span(1,4),span(1,2)],[span(1,4),span(3,4)])
  assert.deepEqual(r.pairs,[{i:0,j:0,iou:1}])
  assert.deepEqual([r.precision,r.recall,r.partial],[0.5,0.5,0])
  assert.deepEqual(r.unmatchedRefs,[1])
  assert.deepEqual(r.unmatchedPredictions,[1])
  const h=scoreSpans([span(1,4)],[span(3,4)])
  assert.deepEqual([h.exact,h.partial,h.recall,h.pairs[0].iou],[0,1,0,0.5])
})
test('reassign an ambiguous overlap without counting any prediction twice',()=>{
  const result=scoreSpans([span(1,6),span(5,8)],[span(3,8),span(1,3)])
  assert.deepEqual(result.pairs.map(p=>[p.i,p.j]),[[0,1],[1,0]])
  const dup=scoreSpans([span(3,7),span(3,7)],[span(3,7)])
  assert.deepEqual([dup.exact,dup.partial,dup.recall],[1,0,0.5])
})
test('different chart, slot or type never match and empty denominators stay undefined',()=>{
  const p=[span(1,3)]
  const r=scoreSpans([span(1,3,'roll'),span(1,3,'tapTrill','000002'),span(1,3,'tapTrill','000001',6)],p)
  assert.equal(r.pairs.length,0)
  assert.equal(scoreSpans([],p).recall,null)
  assert.equal(scoreSpans(p,[]).precision,null)
  assert.throws(()=>scoreSpans([span(7,6)],p))
})
