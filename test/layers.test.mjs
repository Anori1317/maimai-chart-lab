import test from 'node:test'
import assert from 'node:assert/strict'
import {parseChart} from '../src/timeline.mjs'
import {analyze} from '../src/patterns.mjs'
import {tapLayers} from '../src/layers.mjs'
import {scoreLayers} from '../src/score.mjs'

const chart=body=>parseChart('&shortid=71\n&inote_5=(120){16}'+body+',\nE')
const inspect=body=>{
  const c=chart(body)
  return tapLayers(c,analyze(c))
}
const pulse=body=>inspect(body).filter(r=>r.layer==='accent')
test('roll and its subgroups keep distinct endings from the last accent',()=>{
  const rows=inspect('7b/3b,4,5,2b,3,4,1b/5b,6,7,8b')
  const main=rows.filter(r=>r.layer==='main')
  const parts=rows.filter(r=>r.layer==='part')
  const accent=rows.find(r=>r.layer==='accent')
  assert.deepEqual(main.map(m=>[m.song,m.grid,m.lastGrid]),[['000071',1,9]])
  assert.deepEqual(parts.map(p=>[p.grid,p.lastGrid,p.parentGrid,p.parentLastGrid]),
    [[1,3,1,9],[4,6,1,9],[7,9,1,9]])
  assert.deepEqual(parts[0].onset,['7b','3b'])
  assert.deepEqual(parts[0].path,['3','4','5'])
  assert.deepEqual(accent.accents,[1,4,7,10])
  assert.deepEqual(accent.sizes,[2,1,2,1])
  assert.deepEqual(accent.related,[[1,9]])
  assert.ok(accent.to>main[0].to)
})
test('alternating accent detector is independent of rolls and never fills interruptions',()=>{
  const c=chart('1b,4,3b/6b,2,8b,2,4b/7b')
  assert.deepEqual(tapLayers(c,analyze(c),{legacy:true}),[])
  const [r]=tapLayers(c,analyze(c))
  assert.deepEqual(r.accents,[1,3,5,7])
  assert.equal(r.period,0.25)
  for(const body of ['1b,2b/3b,,4b,5b/6b','1b,2b/3b,B4,4b,5b/6b',
    '1b,2b/3,4b,5b/6b','1b,2b/3b,{8}4b,5b/6b','1b/2,2b/1,1b/2,2b/1'])
    assert.deepEqual(pulse(body),[],body)
})
test('changing pulse interval starts a fresh run at the shared anchor',()=>{
  const [r]=pulse('1b,2b/3b,{8}4b,1b/4b,8b,2b/7b')
  assert.deepEqual(r.accents,[3,4,5,6])
})
test('isolated accents across gaps yield distinct one-cell children',()=>{
  const rows=inspect('6b,,6b,,6b')
  assert.equal(rows[0].kind,'roll')
  assert.deepEqual(rows.slice(1).map(r=>[r.kind,r.grid,r.lastGrid]),
    [['singleCell',1,1],['singleCell',3,3],['singleCell',5,5]])
  assert.deepEqual(Object.values(scoreLayers(rows,rows)).map(x=>x.exact),[1,3,0])
})
test('equal bounds alone do not match wrong parents, layers or interior accents',()=>{
  const base={song:'002001',slot:5,layer:'main',kind:'roll',grid:1,lastGrid:12}
  const other={...base,lastGrid:15}
  const child={...base,layer:'part',kind:'tapSweep',lastGrid:4,parentGrid:1,parentLastGrid:12}
  const rhythm={...base,layer:'accent',kind:'alternating',accents:[1,4,8,12]}
  const a=scoreLayers([base,child,rhythm],[other,{...child,parentLastGrid:15},{...rhythm,accents:[1,5,8,12]}])
  assert.equal(a.main.partial,1)
  assert.equal(a.part.pairs.length,0)
  assert.equal(a.accent.pairs.length,0)
  assert.throws(()=>scoreLayers([child],[]),/子组/)
  assert.throws(()=>scoreLayers([{...rhythm,accents:[1,4,2,12]}],[]),/重音/)
})
