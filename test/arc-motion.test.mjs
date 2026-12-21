import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {parseChart} from '../src/timeline.mjs'
import {planMotion} from '../src/arc-motion.mjs'

const EPS=1e-7
function run(body,config) {
  const c=parseChart('&inote_5=(120){4}'+body+',\nE')
  const targets=c.points.filter(p=>p.objects.some(o=>o.type==='touch'))
  return planMotion(c,c.branches[0],targets,config)
}

function verify(result,option,start,end) {
  const {progress,steps,order,launch,tail}=option
  assert.ok(Number.isFinite(option.score))
  assert.deepEqual(progress.map(s=>s.key),result.arc)
  assert.equal(progress[0].sec,start)
  assert.equal(progress[0].hand,launch)
  assert.equal(progress.at(-1).sec,end)
  assert.equal(progress.at(-1).hand,tail)
  assert.equal(steps.filter(s=>s.role==='touch').map(s=>s.hand).join(''),order)
  const sweeps=steps.filter(s=>s.role==='sweep')
  assert.equal(sweeps.length,progress.length-1)
  for(const [i,s] of sweeps.entries()) {
    const p=progress[i+1],prev=progress[i]
    assert.equal(p.from,prev.key)
    assert.ok(p.start>=prev.sec && p.start<p.sec)
    assert.ok(p.lead>=0 && p.lead<=result.period+EPS)
    assert.ok(Math.abs(p.nominal-p.sec-p.lead)<EPS)
    assert.equal(s.sec,p.start)
    assert.equal(s.release,p.sec)
    assert.equal(s.hand,p.hand)
    assert.equal(p.phase==='handoff',p.hand!==prev.hand)
  }
  for(const hand of ['L','R']) {
    let free=-Infinity
    for(const s of steps.filter(s=>s.hand===hand)) {
      assert.ok(s.sec>=free-EPS)
      if(s.distance>EPS) assert.ok(s.sec>free+EPS)
      if(s.role==='touch') assert.ok(s.sec>free+EPS)
      free=s.release
    }
  }
}

test('round arc direction depends on start, full turn retains eight traversals',()=>{
  for(const [shape,path] of [['6<3','678123'],['6>3','6543'],['1<7','187'],
    ['1>1','123456781'],['1^3','123'],['1^6','1876']]) {
    const r=run(shape+'[4:8],,B5')
    assert.equal(r.arc.join(''),path)
    for(const option of r.options) verify(r,option,0.5,4.5)
  }
})

test('experimental early tail frees the hand at the actual checkpoint, not before',()=>{
  const body='1<7[4:4],,B5,,,B4'
  assert.throws(()=>run(body,{earlyTail:true,allowLead:false}))
  const options=run(body,{earlyTail:true}).options
  const advanced=options.filter(o=>o.progress.at(-1).lead>EPS)
  assert.ok(advanced.length)
  for(const o of advanced){
    const end=o.progress.at(-1).sec
    assert.ok(end<2.5)
    assert.equal(o.steps.find(s=>s.role==='tail').sec,end)
    assert.equal(o.steps.at(-1).role,'touch')
  }
})

test('one best path per order, touch at the tail needs another hand',()=>{
  const body='1<7[4:4],,B5,,,B4'
  const result=run(body)
  assert.equal(result.exact,true)
  assert.deepEqual([...result.ranking].sort(),['LL','LR','RL','RR'])
  const scores=[]
  for(const order of result.ranking) {
    const r=run(body,{order})
    assert.deepEqual(r.ranking,[order])
    const o=r.options[0]
    assert.notEqual(o.tail,order.at(-1))
    verify(r,o,0.5,2.5)
    scores.push(o.score)
  }
  assert.deepEqual(scores,[...scores].sort((a,b)=>a-b))
  assert.deepEqual(scores.slice(0,3),result.options.map(o=>o.score))
  assert.deepEqual(run(body,{order:'L?'}).ranking.sort(),['LL','LR'])
  assert.throws(()=>run(body,{order:'LX'}),/触摸顺序/)
  assert.throws(()=>run(body,{order:'L'}),/触摸顺序/)
  assert.throws(()=>run(body,{order:['L','R']}),/触摸顺序/)
})

test('simultaneous launch uses the opposite hand, zero wait reuses the head',()=>{
  const r=run('1<7[4:4],B8,,,,B7')
  for(const o of r.options) {
    verify(r,o,0.5,2.5)
    assert.notEqual(o.launch,o.order[0])
    assert.notEqual(o.tail,o.order[1])
  }
  const instant=run('1<7[0##4:4]/3,,B5,,B6')
  for(const o of instant.options) {
    verify(instant,o,0,2)
    assert.equal(o.launch,o.head)
  }
})

test('a hand can leave the path for a touch and must travel back before resuming',()=>{
  const body='6<3[4:12],,B5,B5,,,,B8,,,B1'
  const r=run(body,{order:'LLLR'}),o=r.options[0]
  verify(r,o,0.5,6.5)
  const back=o.progress.find(s=>s.phase==='resume')
  assert.ok(back)
  assert.ok(o.steps.some(s=>s.role==='touch' && s.hand===back.hand &&
    s.sec>o.progress[back.index-1].sec && s.sec<back.start))
  assert.ok(o.progress.some(s=>s.lead>EPS))
  const fixed=run(body,{order:o.order,allowLead:false}).options[0]
  assert.ok(fixed.progress.every(s=>s.lead===0))
  assert.ok(fixed.score>=o.score)
})

test('unmodeled geometry and concurrent actions defer instead of inventing paths',()=>{
  for(const body of ['1-5[4:4],,B5','1^5[4:4],,B5','1<7[4:4],,B5,4h[4:1]',
    '1<7[4:4],,B5,2>5[4:4]','1<7[4:4],,B5/B4','1<7[4:4],,B5,3']) {
    const r=run(body)
    assert.equal(r.options,undefined)
    assert.ok(r.pending)
  }
})

test('a clipped search reports its limits, pinned orders can still be solved exactly',()=>{
  const body='6<3[4:11],,B1,B2,B3,B4,B5,B6,B7,B8,B1,B2'
  const approx=run(body)
  assert.equal(approx.exact,false)
  assert.ok(approx.ranking.length<=approx.parameters.beam)
  const pinned=run(body,{order:approx.ranking[0]})
  assert.equal(pinned.exact,true)
  assert.ok(pinned.options[0].score<=approx.options[0].score)
})

test('optional sølips long arc retains all 256 orders and serializable handoffs',
  {skip:!process.env.SOLIPS_CHART},()=>{
    const c=parseChart(readFileSync(process.env.SOLIPS_CHART,'utf8'))
    const b=c.branches.find(b=>Math.abs(b.at-68.141)<0.001)
    const targets=c.points.filter(p=>p.sec>=b.start-EPS && p.sec<=b.end+EPS)
    const r=planMotion(c,b,targets)
    assert.equal(r.exact,true)
    assert.equal(new Set(r.ranking).size,256)
    assert.equal(r.arc.join(''),'678123')
    assert.deepEqual(JSON.parse(JSON.stringify(r)),r)
    assert.ok(r.options.some(o=>o.progress.some(s=>s.phase==='handoff')))
    for(const o of r.options) verify(r,o,b.start,b.end)
  })
