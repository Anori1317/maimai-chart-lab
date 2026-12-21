import test from 'node:test'
import assert from 'node:assert/strict'
import { parseChart } from '../src/timeline.mjs'
import { analyze, inspectTaps } from '../src/patterns.mjs'
import { planTaps } from '../src/assign.mjs'
const chart=body=>parseChart('&inote_5=(120){16}'+body+',\nE')

test('manual selection uses nonempty grid endpoints and never adds a detection',()=>{
  const c=chart('1,2,,4/5,6')
  assert.throws(()=>inspectTaps(c,'2-3'),/非空格/)
  assert.throws(()=>inspectTaps(c,'4-2'),/非空格/)
  assert.throws(()=>inspectTaps(c,'1:5'),/起格/)
  const w=inspectTaps(c,'1-5')
  assert.deepEqual([w.count,w.objects,w.hands.options[0].byGrid.length],[4,5,4])
  assert.deepEqual(analyze(c),[])
})

// Independent enumeration of all legal one/two-key assignments without holds.
function brute(c,first,last) {
  const costs=new Map()
  function visit(i,prev,label,cost) {
    if(i===c.points.length) {
      costs.set(label,Math.min(cost,costs.get(label)??Infinity))
      return
    }
    const p=c.points[i]
    for(const order of ['LR','RL']) {
      const hands={...prev}
      let sum=cost
      for(const [k,o] of p.objects.entries()) {
        const hand=order[k], old=prev[hand]
        const angle=(+o.key-0.5)*Math.PI/4
        const x=Math.sin(angle), y=-Math.cos(angle)
        if(old) sum+=Math.hypot(old.x-x,old.y-y)/Math.max(0.04,p.sec-old.time)
        if((hand==='L'&&x>0)||(hand==='R'&&x<0)) sum+=0.8
        hands[hand]={x,y,time:p.sec}
      }
      if(p.objects.length===2 && hands.L.x>hands.R.x+0.05) sum+=2
      const code=i>=first&&i<=last?order.slice(0,p.objects.length):''
      visit(i+1,hands,label+code,sum)
    }
  }
  visit(0,{},'',0)
  return costs
}

test('state compression preserves the top three core sequences with optional context',()=>{
  for(const [notes,lo,hi] of [['8,7,6,5,4,3,2,1',0,7],['5,1,2,8/3,4,5/6,7,8,4',1,7],
    ['4/8,1,8,1,8,1,8,5/7',1,6],['1/8,2/7,3/6,4/5',0,3]]) {
    const c=chart(notes),costs=brute(c,lo,hi)
    const {options}=planTaps(c,lo,hi)
    const best=[...costs.values()].sort((a,b)=>a-b).slice(0,3)
    assert.equal(new Set(options.map(o=>o.order)).size,3)
    for(const [i,o] of options.entries()){
      assert.ok(Math.abs(o.score-best[i])<1e-7)
      assert.ok(Math.abs(o.score-costs.get(o.order))<1e-7)
      assert.equal(o.order,o.byGrid.map(g=>g.hands).join(''))
    }
  }
})
test('carried hold reserves one hand and makes a simultaneous pair impossible',()=>{
  const c=chart('7h[4:4],3,1b,2,3,4')
  const {options}=planTaps(c,2,5)
  assert.equal(options.length,2)
  for(const o of options) {
    assert.equal(new Set(o.order).size,1)
    assert.notEqual(o.steps[0].hand,o.order[0])
  }
  assert.equal(planTaps(chart('7h[4:4],3,1b,2/8,3,4'),2,5).options,undefined)
})
test('unresolved slides and three-contact chords do not produce false certainty',()=>{
  const m=analyze(chart('1-5[4:4],4b,5,6,7')).find(x=>x.kind==='tapSweep')
  assert.match(m.evidence.hands.pending,/轨迹/)
  assert.equal(m.evidence.hands.options,undefined)
  assert.equal(planTaps(chart('1/2/3'),0,0).options,undefined)
})
test('drop optional context only when the preceding slide is already finished',()=>{
  const c=chart('1-5[32:1],,,,2,3b,4,5,6,6-1[8:1]')
  const h=planTaps(c,2,5)
  assert.deepEqual(h.excluded,[5,10])
  assert.equal(h.options[0].steps.length,4)
  const atTail=chart('1-5[16:1],,,,2,3b,4,5,6')
  assert.match(planTaps(atTail,2,5).pending,/轨迹/)
  assert.equal(planTaps(atTail,2,5).options,undefined)
})
test('chord choices are tied to source object order and not split into two times',()=>{
  const m=analyze(chart('7b,8,1/2,3,4'))[0]
  for(const o of m.evidence.hands.options) {
    const chord=o.steps.filter(s=>s.grid===3)
    assert.equal(chord.length,2)
    assert.equal(chord[0].sec,chord[1].sec)
    assert.notEqual(chord[0].hand,chord[1].hand)
    assert.deepEqual(chord.map(s=>s.keys[0]),['1','2'])
    assert.equal(o.byGrid[2].hands,chord.map(s=>s.hand).join(''))
  }
})
