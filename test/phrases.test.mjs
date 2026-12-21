import test from 'node:test'
import assert from 'node:assert/strict'
import {parseChart} from '../src/timeline.mjs'
import {analyze} from '../src/patterns.mjs'
import {tapLayers} from '../src/layers.mjs'
const chart=body=>parseChart('&shortid=41\n&inote_5=(180){16}'+body+',\nE')
const inspect=body=>{const c=chart(body);return tapLayers(c,analyze(c))}
const mains=body=>inspect(body).filter(r=>r.layer==='main')
test('a regular repeated phrase owns every cell without counting local windows again',()=>{
  const p='2,3,4,5,6b,7,8,1', q='7,6,5,4,7,6,5,4'
  const rows=inspect([p,q,p,q].join(','))
  assert.deepEqual(rows.map(r=>[r.layer,r.kind,r.grid,r.lastGrid]),[
    ['main','roll',1,32],['part','tapSweep',1,8],['part','motif',9,16],
    ['part','tapSweep',17,24],['part','motif',25,32]])
  const bad=[p,q,p,q].join(',').replace('7,6,5,4,7,6','7,6,5,4,2,6')
  assert.ok(!mains(bad).some(r=>r.source==='tapPhrase'))
})
test('each anchor must introduce a valid sweep, empty grid gaps can change length',()=>{
  const line='2b,3,4,5,7b,,6,,5,,4,,8b,1,2,3'
  const rows=inspect(line)
  assert.equal(rows[0].source,'tapPhrase')
  assert.deepEqual(rows.slice(1).map(r=>[r.direction,r.parentGrid,r.parentLastGrid]),[[1,1,16],[-1,1,16],[1,1,16]])
  for(const cut of [',B1,',',,,' ,',2h[4:1],']) {
    assert.ok(!mains(line.replace('7b,,','7b'+cut)).some(r=>r.source==='tapPhrase'))
  }
})
test('repeated full-break pairs, same-cell runs and single sweeps remain distinct',()=>{
  const pair=inspect('1b,5b,1b,5b,1b,5b')
  assert.deepEqual(pair.slice(1).map(r=>r.kind),['motif','motif','motif'])
  const steps=inspect('4b,4b,4b,4b/7b,7b/4b,4b/7b')
  assert.deepEqual(steps.slice(1).map(r=>r.kind),['singleCell','singleCell'])
  assert.equal(mains('7b,8b,1b,2b')[0].kind,'tapSweep')
  assert.equal(mains('1b,3b,2b,5b').length,0)
})
test('a short staircase needs another complete motif with the same rhythmic accent',()=>{
  assert.deepEqual(mains('6,7,8b'),[])
  assert.deepEqual(mains('6,7,8b,,3,2,1b'),[])
  assert.deepEqual(mains('6,7,8b,,1b,2,3'),[])
  assert.deepEqual(mains('6,7,8b,,1,2,3b').map(r=>r.grid),[1,5])
  assert.deepEqual(mains('6,7,8b,,{32}1,2,3b'),[])
  assert.deepEqual(mains('1,2,3,4/7b').map(r=>r.lastGrid),[4])
  assert.deepEqual(mains('1,2,3,5/7b'),[])
})
