import test from 'node:test'
import assert from 'node:assert/strict'
import { parseChart, activeAt } from '../src/timeline.mjs'
import { planHolds } from '../src/assign.mjs'
import { candidates } from '../src/hands.mjs'
import { analyze } from '../src/patterns.mjs'
const chart=body=>parseChart('&inote_5=(120){4}'+body+'\nE')

test('chain legs share one trajectory clock, independent shared-head branches',()=>{
  const c=chart('8-4pp5[2:3]*-4qq3[2:3]b,')
  const [a,b]=c.branches
  assert.equal(c.branches.length,2)
  assert.equal(a.headId,b.headId)
  assert.deepEqual(a.legs,[{from:'8',shape:'-',to:'4'},{from:'4',shape:'pp',to:'5'}])
  assert.equal(b.to,'3')
  assert.equal(b.break,true)
  assert.equal(a.end,3.5)
  assert.equal(b.start,0.5)
  assert.equal(activeAt(c,1).length,2)
  assert.throws(()=>chart('1-4x-3[4:1],'),/路径/)
  assert.throws(()=>chart('1-4[4:1]-3[4:1],'),/轨迹/)
})
test('hold in seconds survives tempo changes and releases exactly',()=>{
  const c=chart('2h[#2.5433],(200)3,')
  assert.equal(c.holds[0].release,2.5433)
  assert.equal(activeAt(c,2.5433).length,0)
})
test('live holds reserve their hands even before the context cell',()=>{
  const c=chart('8h[4:5],2,3,1,')
  const plan=planHolds(c,2,2)
  assert.deepEqual(plan.entering,[c.holds[0].id])
  for(const candidate of plan.options) {
    const [first,...rest]=candidate.steps
    assert.equal(first.role,'carry')
    assert.ok(rest.every(t=>t.hand!==first.hand))
  }
  assert.match(planHolds(chart('1h[4:3],2,4/6,'),2,2).pending,/冲突/)
})
test('immediate release permits a new job but relocation is flagged',()=>{
  const c=chart('1h[4:1]/8h[4:1],3/6,')
  const r=planHolds(c,0,1)
  assert.ok(r.options.length)
  for(const option of r.options) {
    for(const t of option.steps.slice(2)) {
      assert.equal(t.gap,0)
      assert.ok(t.risks.includes('释放即换位'))
    }
  }
})
test('simultaneous pair of nearby touches keeps both IDs; remote touches unresolved',()=>{
  const c=chart('1h[8:1]/B6/E6,7h[8:1]/B4/E4,')
  const h=analyze(c)[0].evidence.hands
  const {steps}=h.options[0]
  assert.deepEqual(steps[1].keys,['B6','E6'])
  assert.equal(steps[1].ids.length,2)
  assert.notEqual(steps[0].hand,steps[1].hand)
  assert.equal(steps[0].release,0.25)
  assert.equal(planHolds(chart('1h[8:1]/B6/E2,'),0,0).options,undefined)
})
test('a coincident tail and touch require separate hands in the endpoint scenario',()=>{
  const c=chart('1<7[4:4],,B5,,,B4,')
  const {hands,endpoints,touches}=analyze(c)[0].evidence
  assert.deepEqual(hands,candidates(c,c.branches[0],touches))
  assert.equal(hands.options[0].tail,undefined)
  assert.equal(endpoints.exact,true)
  assert.deepEqual([...endpoints.ranking].sort(),['LL','LR','RL','RR'])
  for(const o of endpoints.options) {
    assert.ok(o.launch && o.tail)
    assert.notEqual(o.order.at(-1),o.tail)
    assert.equal(o.steps.at(-1).sec,2.5)
  }
})
test('reaching a second simultaneous branch is not silently assumed',()=>{
  const c=chart('1<7[4:4]*q4[4:5],,B5,B4,')
  const results=analyze(c)
  assert.equal(results.length,1)
  assert.equal(results[0].evidence.branches.length,2)
  assert.equal(results[0].evidence.endpoints.options,undefined)
  const mixed=analyze(chart('1<7[4:4]*q4[4:3],,B5,B4,'))
  assert.equal(mixed[0].evidence.branches.length,1)
  assert.equal(mixed[0].evidence.endpoints.options,undefined)
})
