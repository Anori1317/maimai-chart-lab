import test from 'node:test'
import assert from 'node:assert/strict'
import {parseChart} from '../src/timeline.mjs'
import {readLabels} from '../src/annotations.mjs'

const c=parseChart('&shortid=5\n&inote_5=(120){4}1,2b,3/4,5,,B1,\nE')
const block={曲号:'000005',槽位:'5',层级:'原串',类别:'含规律',起格:'1',止格:'4',
  起秒:'0.000000',止秒:'1.500000',原谱行:'2',逐格原文:'1 | 2b | 3/4 | 5',重音格号:'2'}
const main={...block,层级:'主组',类别:'同向绕键'}
test('the same extent can serve as coverage and a scored reference only once',()=>{
  const r=readLabels(c,[block,main])
  assert.deepEqual(r.errors,[])
  assert.equal(r.blocks,1)
  assert.equal(r.refs.length,1)
  assert.equal(r.refs[0].kind,'tapSweep')
  assert.deepEqual(r.refs[0].accents,[2])
  const other=readLabels(c,[block,{...main,类别:'其他规律'}])
  assert.equal(other.refs.length,0)
  assert.equal(other.omitted.length,1)
})
test('reject duplicate or absent blocks, lost zeros and invented evidence',()=>{
  for(const rows of [[],[main],[block,block],[block,main,main]]) assert.ok(readLabels(c,rows).errors.length)
  for(const change of [{曲号:'5'},{原谱行:'3'},{起格:'2'},{止格:'5'},{重音格号:'3'},
    {逐格原文:'1|2b|3|5'},{起秒:''},{止秒:'2.5'},{层级:'子组',父组起格:'1',父组止格:'3'}])
    assert.ok(readLabels(c,[block,{...main,...change}]).errors.length,JSON.stringify(change))
})
