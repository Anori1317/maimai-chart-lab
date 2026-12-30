"""Build local-only listening examples. Run from the project root."""
import base64, csv, hashlib, html, io, json, wave
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

root = Path('early/outputs/MiaCode-MCP/charts')
out = Path('outputs/A3-1-短串补音')
work = Path('work/a3-1')
songs = json.loads(Path('work/features/cases.json').read_bytes())
sources = json.loads(Path('work/features/sources.json').read_bytes())
options = list(csv.DictReader((out/'options.csv').open(encoding='utf-8-sig')))
rate = 24000
page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>短串补音试听 · A3-1</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;background:#101a29;color:#e8eef7;font:16px/1.65 "Microsoft YaHei",sans-serif;max-width:880px;padding:38px 16px}article{background:#192940;border:1px solid #354961;margin:22px 0;padding:20px;border-radius:14px}h1,h2,p{margin:6px 0 14px}small,p{color:#b7c8dc}b,summary{color:#7ce1ce}summary{cursor:pointer;padding-top:8px}audio{width:100%;height:42px;display:block;margin:8px 0}section{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}i{position:absolute;height:76%;top:12%;border-left:2px solid #8aa7c7}i.new{border-color:#ffbd5b;border-width:4px}.bar{position:relative;height:32px;background:#0f1b2c;margin:6px 0 10px} @media(max-width:640px){section{grid-template-columns:1fr}}
</style><b>舞萌 DX　/　A3-1</b><h1>这一声该不该补？</h1>
<p>五个验证折都选择不补音，实际输出等同 M3。这里手动打开一个已生成的候选，演示它对节奏和停顿的影响。每段 6 秒，先听原声，再比较 A、B 两套点击。两个版本只差一声，展开可查时间和谱面对照。</p>"""
def render(src, times, left):
    z=src.copy()
    for t in times:
        j=round((t-left)*rate)
        if not 0<=j<len(z):continue
        u=np.arange(min(624,len(z)-j))/rate
        z[j:j+len(u)]+=.40*np.sin(2*np.pi*1400*u)*np.exp(-155*u)*np.minimum(u*3600,1)
    return np.rint(z*32767).astype('<i2')
def encode(data):
    b=io.BytesIO()
    with wave.open(b,'wb') as w:
        w.setparams((1,2,rate,0,'NONE','NONE'))
        w.writeframes(data.tobytes())
    return base64.b64encode(b.getvalue()).decode()
examples = json.loads(Path("work/a3-1/listen.local.json").read_bytes())
for sid,sec,l,reverse,reason in examples:
    row=next(r for r in songs if r['id']==sid and r['slot']==5)
    op=next(r for r in options if r['id']==sid and r['slot']=='5' and float(r['sec'])==sec)
    assert op['model']=='0'
    b=np.load(work/(sid+'-5.npz'))['base']
    path=root/row['folder']/'track.mp3'
    assert sources[hashlib.sha256(path.read_bytes()).hexdigest()]==sid
    a,sr=sf.read(path,dtype='float32',always_2d=True)
    a=resample_poly(a.mean(axis=1),rate,sr)[round(l*rate):round((l+6)*rate)]
    assert len(a)==rate*6
    a*=.51/np.max(abs(a))
    base=render(a,b,l)
    alt=render(a,np.sort(np.r_[b,sec]),l)
    changed=np.flatnonzero(base!=alt)
    j=round((sec-l)*rate)
    assert len(changed)>400 and j<=changed.min()<=changed.max()<j+624
    page+=f'<article><h2>{html.escape(row["folder"][7:])}</h2><small>MASTER　·　原曲 {l:.1f}–{l+6:.1f} 秒　·　留意片段第 {sec-l:.2f} 秒</small><section>'
    for label,data in zip(['原声','A','B'],[render(a,[],l),alt if reverse else base,base if reverse else alt]):
        page+=f'<label>{label}<audio controls preload="metadata" src="data:audio/wav;base64,{encode(data)}"></audio></label>'
    page+=f'</section><details><summary>查看版本和差异</summary><p>{"B" if reverse else "A"} 为 M3 原版及实际输出，{"A" if reverse else "B"} 为手动补音。{reason} 候选偏好分 {float(op["score"]):.3f}。</p>'
    for label,arr in [('原谱时刻',row['times']),('M3 和示范补点（橙色）',np.r_[b,sec])]:
        page+=f'<small>{label}　·　放大补点前后 0.8 秒</small><div class="bar">'
        for t in arr:
            if abs(t-sec)<.8:
                page+=f'<i class="{"new" if t==sec and label.startswith("M3") else ""}" title="{t:.3f} 秒" style="left:{50+(t-sec)*62.5:.4f}%"></i>'
        page+='</div>'
    page+='</details></article>'
page+='''<p>仅供本机复核。示例按已知谱面结果选取，未做独立听辨。</p><script>
for(const a of document.querySelectorAll('audio'))a.onplay=()=>{for(const b of document.querySelectorAll('audio'))if(b!==a)b.pause()}
</script></html>'''
with (out/'补音对照.html').open('x',encoding='utf8') as f:f.write(page)
print('3 examples, 9 WAVs, one changed click per pair')
