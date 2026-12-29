"""Local distribution report from sealed tables only."""
from allow import *
from html import escape as esc

def records(name):
    with (OUT/(name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def panel(title,values):
    peak=max(values.values())
    html='<section><h2>'+esc(title)+' <small>n = '+str(sum(values.values()))+'</small></h2>'
    for key,n in values.items():
        html+=f'<div class="row"><span>{esc(str(key))}</span><i style="width:{n/peak*100:.2f}%"></i><b>{n}</b></div>'
    return html+'</section>'

def main():
    for f,h in read(OUT/'seal.json')['files'].items():assert sha(f)==h
    songs=records('songs')
    p=records('projects')
    charts=[x for x in records('charts') if x['status']=='ok']
    dist={}
    dist['曲风 · 曲组']=dict(Counter(r['genre'] for r in songs).most_common())
    dist['标称 BPM · 曲组']={k:sum(lo<=float(r['bpm'])<hi for r in songs) for k,lo,hi in
                          [('低于 120',0,120),('120–149',120,150),('150–179',150,180),('180–199',180,200),
                           ('200–249',200,250),('250 及以上',250,9999)]}
    for slot,tag in zip('456','红紫白'):
        selected=[q for q in charts if q['slot']==slot]
        dist[tag+'谱 · 定数整数部分']=dict(sorted(Counter(int(float(q['level'])) for q in selected).items()))
        dist[tag+'谱 · 相邻起头毫秒']={label:sum(int(q[key]) for q in selected) for label,key in
                               zip(['<40','[40, 80)','[80, 125)','≥125'],['lt40','ms40_80','ms80_125','ge125'])}
    dist['版本 · 工程']=dict(Counter(r['version'] for r in p).most_common())
    dist['原署名 · 谱面']=dict(Counter(q['designer'] or '未标' for q in charts).most_common())
    table(OUT/'distribution.csv',[dict(metric=k,category=t,n=v) for k,d in dist.items() for t,v in d.items()])
    text="""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>舞萌 · 本地曲库 01</title>
<style>
body{margin:0;background:#eef3f6;color:#102942;font:15px/1.6 'Segoe UI','Microsoft YaHei',sans-serif}main{max-width:1180px;margin:auto;padding:28px}
header{background:#102942;color:white;padding:24px 32px;border-radius:16px}h1{font-size:27px;margin:6px 0}small{font-weight:400;color:#60748a}header small{color:#90dace}
.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr));margin:20px 0;align-items:start}
section{background:white;padding:20px;border-radius:14px;max-height:440px;overflow:auto}h2{font-size:17px;margin:0 0 12px}
.row{display:grid;grid-template-columns:minmax(120px,48%) 1fr 52px;align-items:center;gap:10px;font-size:14px;margin:6px 0}
span{overflow-wrap:anywhere}i{height:10px;background:#158376;border-radius:5px}b{text-align:right;font-variant-numeric:tabular-nums}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px}td,th{border-bottom:1px solid #ddd;text-align:left;padding:6px 10px}th{position:sticky;top:-20px;background:#eff6fa}
input{padding:9px;border:1px solid #a2bace;border-radius:6px;margin-bottom:10px;width:80%}
</style><main><header><small>舞萌 DX　/　本地扩库 01　/　2026.12.29</small>
<h1>88 个独立曲组　·　距 500 首还差 412 首</h1>89 个工程　/　红 89　紫 89　白 15　/　历史 34 曲仅供训练候选或回归，新 54 曲未划分</header>
<p>按本地资料与自动质检统计。白谱缺档不作负例。条形相对各图最高项缩放。相邻起头来自谱面，不能代表真实音乐的全部起音。版本与署名表可滚动。</p>
<section><h2>工程索引 <small>定数按红、紫、白列出</small></h2>
<input placeholder="搜索曲号、曲名、曲风、批次或版本" aria-label="筛选工程" oninput="for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.innerText.toLowerCase().includes(this.value.toLowerCase())">
<table><thead><tr><th>曲号</th><th>曲组</th><th>批次</th><th>曲名</th><th>定数</th><th>BPM</th><th>曲风</th><th>版本</th></tr></thead><tbody>"""
    for r in p:
        levels={q['slot']:q['level'] for q in charts if q['id']==r['id']}
        cells=[r['id'],r['group'],'历史' if r['batch']=='old' else '新归档',r['title'] or '（空白标题）',
               ' / '.join(levels.get(i,'—') for i in '456'),r['bpm'],r['genre'],r['version']]
        text+='<tr>'+''.join('<td>'+esc(v)+'</td>' for v in cells)+'</tr>'
    text+='</tbody></table></section><div class="grid">'+''.join(panel(k,d) for k,d in dist.items())+'</div></main></html>'
    with (OUT/'index.html').open('x',encoding='utf8') as f:f.write(text)
    write(OUT/'delivery.json',{p.relative_to(ROOT).as_posix():sha(p) for p in [HERE/'view.py',OUT/'index.html',
          OUT/'distribution.csv',OUT/'seal.json']})

if __name__=='__main__':main()
