import test from 'node:test'
import assert from 'node:assert/strict'
import {parseChart} from '../src/timeline.mjs'
import {textures} from '../src/texture.mjs'

const chart=body=>parseChart('&inote_5=(120){16}'+body+',\nE')
const find=body=>textures(chart(body))
const kinds=body=>find(body).map(x=>x.kind)

test('两键交替按秒比较，允许空格、EX 和换分母，证据仍能回溯原谱',()=>{
  const c=chart('1,,5,,\n1x,,5,,1,,5')
  const before=JSON.stringify(c)
  const result=textures(c)
  assert.equal(JSON.stringify(c),before)
  assert.equal(result.length,1)
  const t=result[0]
  assert.equal(t.kind,'tapAlternation')
  assert.deepEqual([t.grid,t.lastGrid,t.line,t.lastLine,t.from,t.to],[1,11,1,2,0,1.375])
  assert.equal(t.evidence.interval,0.25)
  assert.deepEqual(t.evidence.cells.map(p=>p.note),['1','5','1x','5','1','5'])
  assert.ok(t.reason && t.label)
  assert.deepEqual(kinds('1,8,(60){32}1,8'),['tapAlternation'])
})

test('同键纵连与交替可共享一个拐点，拒绝短串、非等间隔及混入其他对象',()=>{
  assert.deepEqual(find('2,2,2,2,1,2,1').map(t=>[t.kind,t.grid,t.lastGrid]),
    [['tapJack',1,4],['tapAlternation',4,7]])
  // The strict pass rejects holds, touches, gaps, sparse onsets and non-equal
  // spacing. Accent taps and star heads are covered by the basic pass below.
  for(const body of ['1,2,1','1,2h[4:1],1,2','1,2/C,1,2',
    '1,2,,1,2','1,,,2,,,1,,,2','(60){8}1,1,1','(300){4}1,1,1'])
    assert.deepEqual(kinds(body),[],body)
})

test('基础点按交替保留绝赞与星头叠加标记，滑轨仍由星轨规则单独识别',()=>{
  const chart150=body=>parseChart('&inote_4=(150){16}'+body+',\nE',4)
  const find150=body=>textures(chart150(body))
  const cases=[
    ['plain','2,6,2,6,2,6',['2','6','2','6','2','6']],
    ['ex','2,6,2x,6,2,6',['2','6','2x','6','2','6']],
    ['break','2,6,2b,6,2,6',['2','6','2b','6','2','6']],
    ['star','2,6,2-6[8:1],6,2,6',['2','6','2-6[8:1]','6','2','6']],
    ['exBreakStar','2,6,2bx-6[8:1],6,2,6',['2','6','2bx-6[8:1]','6','2','6']]
  ]
  for(const [name,body,notes] of cases) {
    const result=find150(body)
    const basic=result.filter(t=>t.kind==='tapBasicAlternation')
    // EX taps already pass the strict matcher; the basic pass does not duplicate them.
    if(name==='plain'||name==='ex') {
      assert.equal(basic.length,0,name)
      assert.ok(result.some(t=>t.kind==='tapAlternation'),name)
      continue
    }
    assert.equal(basic.length,1,name)
    const t=basic[0]
    assert.deepEqual([t.grid,t.lastGrid],[1,6],name)
    assert.deepEqual(t.evidence.cells.map(c=>c.note),notes,name)
    assert.ok(t.evidence.cells.some(c=>c.objects.some(o=>o.break||o.branches)),name)
    const expectedPositions=(name==='break'||name==='exBreakStar')?[3]:[]
    assert.deepEqual(t.evidence.breakPositions,expectedPositions,name)
    // Strict accent-free alternation still excludes break and star-head cells.
    assert.ok(!result.some(t=>t.kind==='tapAlternation'),name)
  }
  // A hold or touch inside the run still rejects the basic matcher.
  assert.deepEqual(find150('2,6,2h[4:1],6,2,6').filter(t=>t.kind==='tapBasicAlternation'),[])
})

test('基础交替结果给出整段运行内 1-based 的 BREAK 位置',()=>{
  const chart150=body=>parseChart('&inote_4=(150){16}'+body+',\nE',4)
  const find150=body=>textures(chart150(body))
  const cases=[
    ['1,8,1,8,1,8,1,8,1b',[9]],
    ['1,8,1,8,1b,8,1,8,1',[5]],
  ]
  for(const [body,positions] of cases){
    const basic=find150(body).filter(t=>t.kind==='tapBasicAlternation')
    assert.equal(basic.length,1,body)
    assert.equal(basic[0].evidence.cells.length,9,body)
    assert.deepEqual(basic[0].evidence.breakPositions,positions,body)
  }
})

test('基础同键纵连保留重音与叠加标记，并记录整段内的 BREAK 位置',()=>{
  const chart150=body=>parseChart('&inote_4=(150){16}'+body+',\nE',4)
  const find150=body=>textures(chart150(body))
  const cases=[
    ['2,2b,2,2',['2','2b','2','2'],[2]],
    ['2,2b,2',['2','2b','2'],[2]],
  ]
  for(const [body,notes,positions] of cases) {
    const result=find150(body)
    const basic=result.filter(t=>t.kind==='tapBasicJack')
    assert.equal(basic.length,1,body)
    const t=basic[0]
    assert.deepEqual([t.grid,t.lastGrid],[1,notes.length],body)
    assert.deepEqual(t.evidence.cells.map(c=>c.note),notes,body)
    assert.deepEqual(t.evidence.breakPositions,positions,body)
    assert.ok(!result.some(x=>x.kind==='tapJack'),body)
  }
})

test('双押以无序键对进行环形比较，区分平移、镜像与原位',()=>{
  const [right]=find('3/7,8/4,1/5')
  const [left]=find('5/1,4/8,7/3')
  assert.equal(right.kind,'chordParallel')
  assert.equal(right.evidence.direction,1)
  assert.equal(left.kind,'chordParallel')
  assert.equal(left.evidence.direction,-1)
  const [mirror]=find('1/8,2/7,6/3,4/5')
  assert.equal(mirror.kind,'chordMirror')
  assert.equal(mirror.evidence.keySumMod8,1)
  assert.deepEqual(kinds('4/1,1/4,4/1'),['chordRepeat'])
  for(const body of ['1/8,2/7,3/8','1/8,2/7b,3/6','1/5,3/7,5/1','1/3,2/4,1/3'])
    assert.deepEqual(kinds(body),[],body)
})

test('同一格的多头或多分支只生成一条错时记录，相同启动不算错时',()=>{
  const result=find('1-5[0.75##0.5]*-4[0.25##0.2]/3-2[0.25##1]')
  assert.equal(result.length,1)
  const [s]=result
  assert.equal(s.kind,'splitLaunch')
  assert.deepEqual([s.grid,s.lastGrid],[1,1])
  assert.deepEqual([s.evidence.heads,s.evidence.branches.length,s.evidence.spread,s.to],[2,3,0.5,1.25])
  assert.deepEqual(kinds('1-5[4:1]/2-6[8:1]'),[])
})

test('逆序按较早的星格聚合，保留实际分支对且不重复计入变等待',()=>{
  const result=find('1-5[1##0.5],3-7[0.2##1],6-2[0.2##1]')
  assert.deepEqual(result.map(t=>t.kind),['launchInversion'])
  const {pairs,branches}=result[0].evidence
  assert.equal(pairs.length,2)
  assert.equal(branches.length,3)
  assert.equal(pairs[0].earlierHead,branches[0].id)
  assert.ok(Math.abs(pairs[0].lead-0.675)<1e-6)
})

test('变等待连续合并，同秒启动允许，等待相同或中间插键时排除',()=>{
  const result=find('1-5[0.4##0.2],3-8[0.35##0.2],6-2[0.3##0.2]')
  assert.deepEqual(result.map(t=>t.kind),['retimedLaunch'])
  assert.equal(result[0].evidence.gaps.length,2)
  for(const gap of result[0].evidence.gaps) {
    assert.equal(gap.head,0.125)
    assert.ok(Math.abs(gap.launch-0.075)<1e-6)
  }
  assert.deepEqual(kinds('1-5[0.5##1],3-7[0.375##1]'),['retimedLaunch'])
  assert.deepEqual(kinds('1-5[0.5##1],3-7[0.5##1]'),[])
  assert.deepEqual(kinds('1-5[0.5##1],2,3-7[0.375##1]'),[])
})

test('小数等待与拍值换算的亚毫秒差异不视为错时或逆序',()=>{
  assert.deepEqual(kinds('1-5[4:1]/3-7[0.5004##1]'),[])
  assert.deepEqual(kinds('1-5[4:1],3-7[0.4999##1]'),[])
  const result=find('1-5[4:1],3-7[0.5001##1],6-2[0.45##1]')
  assert.deepEqual(result.map(t=>[t.kind,t.grid,t.lastGrid]),[['retimedLaunch',2,3]])
  assert.deepEqual(kinds('1-5[4:1],3-7[0.3749##1]'),['retimedLaunch'])
})

test('星触复合区分跨入、启动、运动、尾点，保留同格多触但不逐支复制',()=>{
  const result=find('Ch[4:2],1-5[0.25##0.5]*-2[0.25##0.5],B1,B2/C,B3,,,B4,B5')
  assert.deepEqual(result.map(t=>t.kind),['slideTouch'])
  const {contacts,cells}=result[0].evidence
  assert.deepEqual(cells.map(c=>c.grid),[1,2,4,5,8])
  assert.deepEqual(contacts.map(c=>c.key),['C','B2','C','B3','B4'])
  assert.deepEqual(contacts.map(c=>c.links[0].phase),['carry','launch','launch','motion','tail'])
  assert.ok(contacts.every(c=>c.links.length===2))
  assert.equal(contacts[0].links[0].overlap,0.5)
  assert.deepEqual(kinds('1-5[4:1]/Ch[4:1],B1'),[])
})
