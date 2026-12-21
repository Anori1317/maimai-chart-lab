import fs from 'node:fs'
import {parseChart} from './timeline.mjs'
import {analyze} from './patterns.mjs'
import {planMotion} from './arc-motion.mjs'

const [source,slot,grid,observations,destination]=process.argv.slice(2)
if(!destination) throw Error('用法：node src/motion-check.mjs <maidata.txt> <槽位> <起星格> <观察.json> <新结果.json>')
const read=file=>fs.readFileSync(file,'utf8').replace(/^\uFEFF/,'')
const chart=parseChart(read(source),+slot)
const found=analyze(chart).filter(m=>m.kind==='arcTouch'&&m.grid===+grid)
if(found.length!==1) throw Error('该格缺少唯一的长弧触摸片段')
const {branch,touches,hands,endpoints,motion}=found[0].evidence
if(!motion.options) throw Error(motion.pending)
const models={hands,endpoints,nominal:planMotion(chart,branch,touches,{allowLead:false}),motion,
  earlyTail:planMotion(chart,branch,touches,{earlyTail:true})}
const {targets,orders}=JSON.parse(read(observations))
if(targets.length!==touches.length || targets.some((t,i)=>t.grid!==touches[i].grid ||
    Math.abs(t.sec-touches[i].sec)>1e-6 || !Number.isFinite(t.sec) || t.key!==touches[i].note))
  throw Error('观察的触摸位置或时间与谱面不符')
if(!Object.keys(orders).length) throw Error('缺少观察手序')
const summary={},paths={}
for(const [name,model] of Object.entries(models)){
  const {ranking,exact}=model
  if(!ranking) throw Error(model.pending)
  const observations={}
  for(const [video,order] of Object.entries(orders)){
    if(typeof order!=='string'||order.length!==touches.length||/[^LR?]/.test(order)) throw Error('手序格式错误')
    const ranks=ranking.flatMap((s,i)=>[...s].every((h,j)=>order[j]==='?'||order[j]===h)?[{order:s,rank:i+1}]:[])
    observations[video]={order,possible:2**[...order].filter(h=>h==='?').length,ranks,
      top3:ranks.filter(r=>r.rank<=3).length}
  }
  summary[name]={exact,total:ranking.length,top3:ranking.slice(0,3),observations}
}
// Restrict the search only for inspecting paths after the rankings have been computed.
for(const {ranks} of Object.values(summary.motion.observations)){
  for(const {order} of ranks.slice(0,8)){
    paths[order]??={fixed:planMotion(chart,branch,touches,{order}).options[0],
      earlyTail:planMotion(chart,branch,touches,{order,earlyTail:true}).options[0]}
  }
}
const report={slot:+slot,grid:+grid,summary,parameters:motion.parameters,options:motion.options,paths}
fs.writeFileSync(destination,JSON.stringify(report,null,2),{flag:'wx'})
console.log(JSON.stringify(summary))
