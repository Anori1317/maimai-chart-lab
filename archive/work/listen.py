"""Render seven short local A/B controls. Do not distribute this generated page."""
import base64, csv, io, json, subprocess, sys, wave
from pathlib import Path
import numpy as np

root = Path(sys.argv[1])
src = json.loads(Path('work/features/cases.json').read_bytes())
pairs = list(csv.DictReader(open('work/full/pairs.csv', encoding='utf-8-sig')))
examples = json.loads(Path("work/listen.local.json").read_bytes())
rate = 24000
def encode(y):
    f = io.BytesIO()
    with wave.open(f, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.rint(np.clip(y,-.99,.99)*32767).astype('<i2').tobytes())
    return base64.b64encode(f.getvalue()).decode()

def clicks(y, starts, focus, offset):
    mix = y.copy()
    for s in (*starts,focus):
        pos = round((s-offset)*rate)
        if not 0 <= pos < len(mix): continue
        t = np.arange(min(int(rate*.037),len(mix)-pos))/rate
        f, vol = (1420,.56) if s==focus else (920,.31)
        mix[pos:pos+len(t)] += vol*np.sin(2*np.pi*f*t)*np.exp(-135*t)*np.minimum(1,t*3400)
    return mix

def ticks(starts,a,b,offset,end):
    def at(s):return 100*(s-offset)/(end-offset)
    lines=''.join(f'<i style="left:{at(s):.4f}%"></i>' for s in starts if offset<s<end)
    return f'<div class="ticks">{lines}<em style="left:{at(a)}%">A</em><em style="left:{at(b)}%">B</em></div>'

html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>谱研 · 同句换一音</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:960px;background:#111820;color:#eff4f5;font:16px/1.7 "Microsoft YaHei",sans-serif;padding:36px 20px 64px}
header{max-width:720px;margin-bottom:32px}h1,h2{line-height:1.25;margin:.35em 0}h1{font-size:clamp(30px,6vw,50px)}
b,summary,em{color:#7de4c3}p,small{color:#bed1db}article{background:#1d2833;padding:clamp(16px,4vw,30px);border:1px solid #334453;border-radius:15px;margin:20px 0}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}audio{width:100%;height:42px;display:block;margin:8px 0}label{font:600 14px/1.4 system-ui;color:#f6d99e}
.ticks{height:52px;position:relative;background:#101921;margin:18px 0;border-radius:6px}.ticks i,.ticks em{position:absolute;bottom:0;border-left:2px solid #8da2b0;height:35%}
.ticks em{border-color:#7de4c3;height:96%;font:600 14px system-ui;padding-left:2px}
summary{cursor:pointer}details{border-top:1px solid #344756;margin-top:14px;padding-top:14px}
details div{color:#ffd497;margin-top:14px}strong{color:#fff}small{font-size:14px}
@media(max-width:640px){.grid{grid-template-columns:1fr;gap:4px}body{padding:25px 12px}article{padding:15px}.ticks em{font-size:11px}}
</style><header><b>谱研　/　M1 听辨实验</b><h1>同一句，只换一个落点</h1><p>先听原声，再比较 A 和 B。低一点的木击声标出两版共有的非空时刻，较高的一声标出候选。两版总数相同，只移动这一声。青色竖线标 A、B，灰线标共有时刻。</p>
<small>7 个开发集案例 · 点击展开查看原谱与模型判断。为听清节奏，同押合为一声，滑行与长押释放不另发声。无法据此判断键位、可玩性或谱师意图。音频已嵌入，仅供本机复核。</small></header>"""
out = Path('outputs/同句换一音.html')
for n,(song,slot,a,b,name,hint,review) in enumerate(examples,1):
    row = next(r for r in src if r['id']==song and r['slot']==slot)
    pair = next(p for p in pairs if p['id']==song and p['slot']==str(slot) and {float(p['kept_s']),float(p['omitted_s'])}=={a,b})
    kept = float(pair['kept_s'])
    omitted = float(pair['omitted_s'])
    start = round((a-1.28)*rate)
    end = round((b+1.48)*rate)
    wav = np.frombuffer(subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(root/row['folder']/'track.mp3'),'-ac','1','-ar',str(rate),'-f','f32le','-']),'<f4')[start:end]
    y = .40*wav/max(.0001,abs(wav).max())
    times = np.array([s for s in row['times'] if start/rate<=s<end/rate])
    ind = np.argmin(abs(times-kept))
    assert abs(times[ind]-kept)<1/rate and np.min(abs(times-omitted))>=.04499
    shared = np.delete(times,ind)
    tracks = [y, clicks(y,shared,a,start/rate), clicks(y,shared,b,start/rate)]
    meta = ('MASTER','Re:MASTER')[slot-5]
    html+=f'<article><b>0{n}　/　{meta}</b><h2>{name}</h2><p>{hint}</p>'+ticks(shared,a,b,start/rate,end/rate)+'<div class="grid">'
    for title,track in zip(['原声',f'A　{a:.3f} s',f'B　{b:.3f} s'],tracks):
        html+=f'<label>{title}<audio preload="none" controls src="data:audio/wav;base64,{encode(track)}"></audio></label>'
    answer = 'A' if a==kept else 'B'
    def vote(k):
        return answer if float(pair[k])==1 else ('B' if answer=='A' else 'A')
    html+=f'</div><details><summary>查看原谱和模型判断</summary><div>原谱 <strong>{answer}</strong>　·　旧邻拍 {vote("base")}　·　加 MuQ {vote("muq")}　·　全部输入 {vote("all")}</div><p>{review}</p></details></article>'
html+='''<script>document.addEventListener("play",e=>{for(const player of document.querySelectorAll("audio"))if(player!==e.target)player.pause()},true)</script></html>'''
out.write_text(html,encoding='utf8')
print(out.stat().st_size)
