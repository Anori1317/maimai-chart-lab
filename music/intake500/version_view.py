"""Offline distribution view. Rebuild from sealed tables without audio access."""
from version_release import *
from html import escape

def render():
    data=records(FINAL/'dist.csv')
    points=records(FINAL/'milestones.csv')
    totals=lib.read(FINAL/'summary.json')
    current=totals['groups']
    def bars(rows,metric):
        r=[x for x in rows if x['metric']==metric]
        if metric in ('谱师署名','版本','曲风'):r=sorted(r,key=lambda x:-int(x['count']))[:6]
        elif metric=='标称 BPM':r.sort(key=lambda x:['<120','120–149','150–179','180–199','≥200'].index(x['label']))
        elif metric.endswith('难度'):r.sort(key=lambda x:['<10','10–<12','12–<13','13–<14','14–<15','≥15'].index(x['label']))
        out='<article><h3>'+metric+(' · 前六' if metric in ('谱师署名','版本') else '')+'</h3><small>共 '+r[0]['total']+' '+r[0]['unit']+'</small>'
        for row in r:
            percent=100*float(row['share'])
            out+=f'<div class="bar"><div>{escape(row["label"])}<b>{int(row["count"]):,} · {percent:.1f}%</b></div><span><i style="width:{percent:.3f}%"></i></span></div>'
        return out+'</article>'
    head="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>舞萌 DX · 本地扩库 03-v1</title>
<style>
body{background:#f4f5f0;color:#173834;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;max-width:1180px;margin:3rem auto;padding:0 4%}
header,footer{padding:1.6rem 0;border-block:1px solid #9eb8b1}h1{font-size:clamp(31px,5vw,50px);letter-spacing:-.035em;margin:.25em 0}h2{margin:0}h3{font-size:18px;margin:0}small,footer{color:#486560}a{color:#086858;margin-right:1em}b{float:right;font-weight:550;font-variant-numeric:tabular-nums}main{margin-top:2rem}summary{cursor:pointer;padding:1rem 0;font-size:20px;font-weight:650}details{border-top:1px solid #b9c9bf}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr));gap:14px;margin:1rem 0 2rem}article{background:white;border-radius:12px;padding:20px}.bar{font-size:14px;margin-top:12px;overflow-wrap:anywhere}.bar span,i{display:block;height:6px;background:#e5eee9;border-radius:4px}.bar i{background:#168278}article:nth-child(3n) i{background:#996127}table{width:100%;text-align:right;border-collapse:collapse;white-space:nowrap}th,td{padding:10px 8px;border-bottom:1px solid #d7ded9}td:first-child,th:first-child{text-align:left}tr:last-child td{font-weight:bold;color:#086858}footer{margin-top:2rem}</style>
<header><small>舞萌 DX　 /　 素材质检　 /　 03-v1　 ·　 本地归档</small>"""
    head+=f'<h1>{current} / 500 个独立曲组</h1><h2>新增 {totals["new_groups"]} 组，还差 {totals["gap"]} 组</h2>'
    head+='<p>同曲与同音源合组。红紫已配齐，白谱缺失单独记录。34 组保留历史用途，332 组未分折。</p>'
    head+='<a href="audit/songs.csv">曲组</a><a href="audit/projects.csv">工程</a><a href="audit/charts.csv">逐谱</a><a href="registered/items.csv">处理明细</a><a href="registered/decisions.csv">特殊分组</a><a href="registered/dist.csv">完整分布</a><a href="registered/seal.json">数据锁</a></header>'
    head+='<main><h2>入库过程</h2><div style="overflow:auto"><table><tr><th>曲组</th><th>工程</th><th>红紫白齐</th><th>谱面</th><th>BPM &lt;120</th><th>BPM ≥200</th><th>变速谱</th><th>署名数</th></tr>'
    for m in points:head+='<tr>'+''.join('<td>'+m[k]+'</td>' for k in ['groups','projects','triple','charts','slow','fast','variable','designer_labels'])+'</tr>'
    head+='</table></div><p>按本次导入顺序回看，所有同组版本同时统计。当前 369 个工程中，300 个来自 PRiSM、CiRCLE 及两代 PLUS。谱师按原署名计，未合并别名。间距按同谱相邻落点时间差统计。</p>'
    for m in reversed(points):
        rows=[x for x in data if x['n']==m['groups']]
        head+='<details'+(' open' if m['groups']==str(current) else '')+'><summary>'+m['groups']+' 组 · '+m['charts']+' 张谱</summary><section>'
        for metric in ['曲风','标称 BPM','版本','红谱难度','紫谱难度','白谱难度','红谱相邻间距','紫谱相邻间距','白谱相邻间距','谱师署名','长押数','滑轨分支数']:
            head+=bars(rows,metric)
        head+='</section></details>'
    return head+"""</main><footer>目录元数据取自 <a href="https://adxdls.saop.cc/">iNote 谱面资源</a><a href="https://adxdls.saop.cc/license">CC BY 4.0</a>已按本地工程归组统计。素材仅限本地使用，未作发行方认证或逐曲听审。</footer></html>"""

if __name__=='__main__':
    target=OUT/'index.html'
    buf=render().encode()
    if target.exists():guard(target.read_bytes()==buf,'page drift')
    else:
        with target.open('xb') as f:f.write(buf)
    print('panels',buf.count(b'<details'),'charts',buf.count(b'<article>'))
