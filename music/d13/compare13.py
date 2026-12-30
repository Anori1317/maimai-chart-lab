"""Create independent timing-only charts and an offline A/T switch. No notes removed."""
from impact13 import *
import build,shutil,json,itertools
from release import P
from listen import pack
DEST=O/'对照工程'
PAGE=DEST/'时间对照.html'

def projects():
    verify(read(d.O/'release-lock.json'));verify(read(d.O/'chart-lock.json'))
    rows,summary=impact()
    check(read(O/'impact.json')==dict(rows=rows,summary=summary),'impact')
    DEST.mkdir(exist_ok=True);(DEST/'charts').mkdir(exist_ok=True)
    server=DEST/'server.mjs'
    if not server.exists():shutil.copyfile(build.SERVER,server)
    check(sha(server)==sha(d.O/'server.mjs'),'MCP')
    build.SERVER=server
    exist=build.mcp([('list_charts',{})])[0]
    results=[];files=[server];data=[]
    for x in read(d.O/'plan.json')['items']:
        i=x['id'];name='D13-'+i;dst=DEST/'charts'/name
        old=P/'charts'/x['project']/'track.mp3'
        pts=read(d.O/'evidence'/(i+'.json'))['points']
        sub=[r for r in rows if r['id']==i]
        check(len(pts)==len(sub),'n')
        shifted=[]
        for p,q in zip(pts,sub):
            check(p['frame']*10==q['ms'] and p['button']==q['button'],'identity')
            shifted.append(dict(p,frame=q['T']//10,sec=(q['T']+2000)/1000,original=x['start']+q['T']/1000))
        txt=build.chart(x,shifted).replace('(150){160}','(125){192}').replace('wholebpm=150','wholebpm=125').replace('title=D10 ','title=D13 ')
        if name not in exist:build.mcp([('create_chart',dict(project=name,text=txt,audio=str(old)))])
        receipt,syntax,bad,counts=build.mcp([(k,dict(project=name)) for k in ['read_chart','check_syntax','check_playability','chart_statistics']])
        check(receipt['text']==txt and not syntax and not bad and counts['5']['tap']==len(shifted),'format')
        check(sha(old)==sha(dst/'track.mp3'),'audio unchanged')
        results.append(dict(id=i,n=len(pts),**build.measure(x,shifted,dst,d.material(x))))
        files.extend([dst/'maidata.txt',dst/'track.mp3'])
        item=pack(x)
        item['dir']='../../D10/试听工程/'+item['dir']
        item.update(shifted=shifted,newDir='charts/'+name+'/',newPath=str(dst/'maidata.txt'),
                    moved=sum(q['move'] for q in sub))
        data.append(item)
    write(O/'chart-checks.json',results)
    write(O/'charts-lock.json',lock(files+[O/'chart-checks.json',O/'impact.json']))
    return data

def render(data):
    page=(d.H10/'player.html').read_text('utf-8-sig')
    def change(old,new):
        nonlocal page
        check(page.count(old)==1,old[:60])
        page=page.replace(old,new)
    change('起音试听 · 舞萌 DX','起音时间对照 · 舞萌 DX')
    change('起音试听 <small class="mono"> / MAIMAI DX　D10','起音时间对照 <small class="mono"> / MAIMAI DX　D13')
    change('let cur=0','let alt=false,second;let cur=0')
    change('<section class="board">','''<div class="row" style="margin-top:16px">
<button id="A" class="active" aria-pressed="true">A　原时刻</button><button id="T" aria-pressed="false">T　瞬态后移 10 ms</button>
<small id="explain"></small></div><section class="board">''')
    change('clicks=ctx.createGain();','clicks=ctx.createGain();second=ctx.createGain();second.connect(ctx.destination);')
    change("clicks.gain.value=$('tick').checked?+$('volume').value*.68:0",
           "const vol=$('tick').checked?+$('volume').value*.68:0;clicks.gain.value=alt?0:vol;second.gain.value=alt?vol:0")
    change("for(let p of t.points)if(p.sec>=offset-1e-8)source(click,clicks,start+Math.max(0,p.sec-offset)/rate,0,1);",
        """for(let [rr,bus] of [[tracks[cur].points,clicks],[tracks[cur].shifted,second]])
 for(let p of rr)if(p.sec>=offset-1e-8)source(click,bus,start+Math.max(0,p.sec-offset)/rate,0,1);""")
    change("function select(i){","""function flip(use){
 alt=use;let a=tracks[cur];t={...a,points:alt?a.shifted:a.points};
 $('path').value=alt?a.newPath:a.path;$('folder').href=alt?a.newDir:a.dir;
 for(let id of ['A','T']){let yes=alt===(id==='T');$(id).classList.toggle('active',yes);$(id).setAttribute('aria-pressed',yes)}
 $('explain').textContent='本曲 '+a.moved+' / '+a.points.length+' 点有差别 · 播放中可切换';
 gains();render()
}
$('A').onclick=()=>flip(false);$('T').onclick=()=>flip(true);
function select(i){""")
    change("b.setAttribute('aria-current',j===i));render()","b.setAttribute('aria-current',j===i));flip(alt)")
    change('上方波形可拖动','A 与 T 使用同一音频和相同 TAP 数，仅比较时间。按 1 / 2 切换。上方波形可拖动')
    change("if(e.code==='Space')","if(e.key==='1'||e.key==='2'){flip(e.key==='2');return}if(e.code==='Space')")
    return page.replace('%%DATA%%',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))
if __name__=='__main__':
    text=render(projects())
    if (O/'seal.json').exists():check(PAGE.read_text('utf8')==text,'page')
    else:PAGE.write_bytes(text.encode())
    print(PAGE,PAGE.stat().st_size)
