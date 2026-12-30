"""Build an independent local listener review page from the locked D10 page."""
from pathlib import Path
import sys
H12=Path(__file__).resolve().parent
sys.path.insert(0,str(H12.parent/'d10'))
import detect as d
O=d.R/'outputs/D12'
PAGE=O/'起音复听.html'

def make():
    d.verify(d.read(d.R/'outputs/D11/seal.json'))
    d.verify(d.read(d.O/'seal.json'));d.verify(d.read(d.O/'chart-lock.json'))
    page=(d.O/'试听工程/起音试听.html').read_text('utf8')
    panel=(H12/'panel.html').read_text('utf-8-sig')
    script=(H12/'review.js').read_text('utf-8-sig').replace('__SIGNATURE__',d.sha(d.O/'chart-lock.json')[:16])
    def patch(k,new):
        nonlocal page
        d.check(page.count(k)==1,'missing or repeated '+k[:50])
        page=page.replace(k,new)
    css="""#review{display:grid;gap:12px;margin-bottom:18px;padding:15px;border:1px solid #34495a;border-radius:13px;background:#131b26}#review .row{gap:7px}#review button{font-size:13px;padding:7px 10px}#focusName{color:#71efcd}#missing{color:#ff9cbf}"""
    patch('</style>',css+'</style>')
    patch('起音试听 · 舞萌 DX','起音复听 · 舞萌 DX')
    patch('起音试听 <small class="mono"> / MAIMAI DX　D10','起音复听 <small class="mono"> / MAIMAI DX　D12')
    patch('<div class="foot">',panel+'<div class="foot">')
    patch("$('folder').href=t.dir","$('folder').href='../D10/试听工程/'+t.dir")
    patch('let x=clamp(X(pos)',"if(!full)paintNotes(a,X,h);let x=clamp(X(pos)")
    patch('paint(wave);paint(detail)','paint(wave);paint(detail);refreshNotes()')
    patch('if(pos>=15.9999)pos=0;',"""const [low,high]=boundaries();
 if(pos>=high-.0001||pos<low)pos=low;""")
    patch('n.start(when,off);return n','if(buf===b)n.start(when,off,high-off);else n.start(when,off);return n')
    patch('for(let p of t.points)if(p.sec>=offset-1e-8)','for(let p of reviewPoints())if(p.sec>=offset-1e-8&&p.sec<high)')
    patch('stop();pos=0;render();if(loop)schedule()', 'stop();pos=low;render();if(loop||clip)schedule()')
    patch('stop();pos=clamp(time,0,16);','stop();if(clip&&(time<clip[0]||time>=clip[1])){clip=null;anchor=null}pos=clamp(time,0,16);')
    patch('stop();cur=i;', 'stop();clip=null;anchor=null;cur=i;')
    patch("if(direction<0)rr.reverse();let p=rr.find(s=>(s-pos)*direction>.001)??rr[0];seek(p)",
       "if(direction<0)rr.reverse();let p=rr.find(s=>(s-(anchor??pos))*direction>.001)??rr[0];if(clip)localPlay(p);else seek(p)")
    patch('drag={resume:run','clip=null;anchor=null;drag={resume:run')
    patch("$('sustain').onclick=()=>{let q=", "$('sustain').onclick=()=>{clip=null;anchor=null;let q=")
    patch('select(0);',script+'\nattach();select(0);')
    import json
    cases=d.read(d.R/'outputs/D11/impact.json')['flagged']
    patch('__CASES__',json.dumps([dict(id=c['id'],sec=c['sec']) for c in cases]))
    return page.replace('clip=null;anchor=null;', 'clip=null;anchor=null;omit=null;').replace('omit=null;omit=null;','omit=null;')
if __name__=='__main__':
    O.mkdir(exist_ok=True)
    html=make()
    if (O/'seal.json').exists():d.check(PAGE.read_text('utf8')==html,'sealed')
    else:PAGE.write_bytes(html.encode())
    print(PAGE,PAGE.stat().st_size)
