from pathlib import Path
import json,hashlib,base64,subprocess,wave,io,numpy as np,csv,sys
root=Path(sys.argv[1])
items=json.loads(Path('work/features/cases.json').read_bytes())
sources=json.loads(Path('work/features/sources.json').read_bytes())
th={r['id']:float(r['threshold']) for r in csv.DictReader(open('work/frames/frames.csv',encoding='utf-8-sig')) if r['input']=='augmented' and r['slot']=='5'}
rate=24000
out=Path('outputs/A1-踩音诊断')
out.mkdir(exist_ok=True)
def wav(src):
 b=io.BytesIO()
 with wave.open(b,'wb') as w:
  w.setparams((1,2,rate,0,'NONE','NONE'))
  w.writeframes(np.rint(np.clip(src,-.999,.999)*32767).astype('<i2').tobytes())
 return base64.b64encode(b.getvalue()).decode()
def mix(src,times,left):
 z=src.copy()
 for pos in times:
  it=round((pos-left)*rate)
  if not 0<=it<len(z):continue
  u=np.arange(min(int(rate*.026),len(z)-it))/rate
  z[it:it+len(u)]+=.42*np.sin(2*np.pi*1400*u)*np.exp(-155*u)*np.minimum(u*3600,1)
 return z
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>踩音对照 · A1</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:970px;background:#101b2a;color:#f5f7ff;font:16px/1.65 "Microsoft YaHei",sans-serif;padding:32px 18px 60px}h1,h2{line-height:1.3;margin:10px 0}p,small{color:#bdcbdf}b,summary{color:#79dfc4}article{background:#1a2b40;border:1px solid #30435a;padding:22px;border-radius:14px;margin:24px 0}audio{width:100%;display:block;height:39px;margin:8px 0}section{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}summary{cursor:pointer;padding:10px 0}.tick{position:relative;height:34px;background:#0d1726;margin:6px 0 14px 0}.tick i{position:absolute;border-left:2px solid #ffc46b;top:15%;bottom:15%}.tick.ref i{border-color:#79dfc4}.tick span{position:absolute;top:0;bottom:0;background:#ffffff12}small{font-size:14px}@media(max-width:660px){section{grid-template-columns:1fr}}
</style><b>舞萌制谱研究　 /　 A1</b><h1>同一乐句，比较两套落点</h1><p>先听原声，再比较 A 和 B 的点击。两版使用同一段音频和相同音量的短击声，同押只响一次。只对比新物件起头，不另外标记滑动和松手。展开后可查看答案及局部落点。</p>"""
for id,name,l,r,fl,fr,desc,rev in json.loads(Path("work/a1_media.local.json").read_bytes()):
 row=next(q for q in items if q['id']==id and q['slot']==5)
 assert Path(row['folder']).name==row['folder'] and row['folder'].startswith(id+' ')
 path=root/row['folder']/'track.mp3'
 assert sources[hashlib.sha256(path.read_bytes()).hexdigest()]==id
 data=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),'-ac','1','-ar',str(rate),'-f','f32le','-'])
 a=np.frombuffer(data,dtype='<f4')[round(l*rate):round(r*rate)].copy()
 assert len(a)==round((r-l)*rate)
 a*=.51/max(abs(a))
 true=[t for t in row['times'] if l<=t<r]
 p=np.load('work/frames/augmented-'+id+'-5.npy')
 pred=[t for t,y in p if y>=th[id] and l<=t<r]
 html+=f'<article><h2>{name}</h2><small>MASTER　·　原曲 {l}–{r} 秒　·　重点听 {fl}–{fr} 秒</small><section>'
 for label,arr in zip(['原声','A','B'],[[],true,pred] if rev else [[],pred,true]):
  html+=f'<label>{label}<audio controls preload="metadata" src="data:audio/wav;base64,{wav(mix(a,arr,l))}"></audio></label>'
 html+='<details><summary>查看版本和时间轴</summary>'+desc
 for label,arr,cl in [('原谱 '+('A' if rev else 'B'),true,'ref'),('M3 '+('B' if rev else 'A'),pred,'pred')]:
  html+=f'<p>{label} · {len(arr)} 个落点</p><div class="tick {cl}"><span style="left:{(fl-l)/(r-l)*100}%;width:{(fr-fl)/(r-l)*100}%"></span>'+''.join(f'<i title="{x:.3f} 秒" style="left:{100*(x-l)/(r-l):.4f}%"></i>' for x in arr)+'</div>'
 html+='</details></article>'
html+='''<small>开发曲回归对照 · 已知原谱的案例 · 仅供本机复核</small><script>for(const a of document.querySelectorAll('audio'))a.addEventListener('play',()=>{for(const b of document.querySelectorAll('audio'))if(a!==b)b.pause()})</script></html>'''
(out/'两曲点击对照.html').write_text(html,encoding='utf8')
print('audio count',html.count('data:audio/'))
