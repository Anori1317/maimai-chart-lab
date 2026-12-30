"""Fixed non-melodic bench signals. No recorded material."""
from pathlib import Path
import sys,os,time,threading
import numpy as np
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H.parent/'d10'))
import detect as d
from detect import R,M,read,write,lock,verify,rel,sha,check,table
W=R/'work/D11';O=R/'outputs/D11';SR=16000
def generate(i):
    rng=np.random.default_rng(11100+i)
    x=np.zeros(20*SR,'f')
    events=[];ends=[]
    f=[183,223,307,369,417,506,633,777][i]
    fade=[2,5,9,14,16,22,28,40][i]
    shift=[-7,3,9,0,-4,6,-2,5][i]
    def tone(at,dur,hz,tail,decay=0,vol=.19):
        t=np.arange(dur*16)/SR
        y=np.sin(2*np.pi*hz*t+rng.random()*6)
        if i%2:y+=.3*np.sin(4*np.pi*hz*t)+.13*np.sin(6*np.pi*hz*t)
        y*=vol*np.minimum(1,t/.001)*np.minimum(1,(dur/1000-t)/(tail/1000))*np.exp(-decay*t)
        start=64000+at*16
        x[start:start+len(y)]+=y
    def strike(at,amp):
        start=64000+at*16
        x[start:start+320]+=rng.normal(0,amp,320)*np.exp(-np.arange(320)/68)
    def ref(ms,kind):events.append(dict(ms=ms,kind=kind))
    for j in range(7):
        at=330+j*1240+shift
        dur=680+int(rng.integers(-60,61))
        stop=at+dur
        tone(at,dur,f,max(1,fade+[0,5,-1,0,0,0,0][j]),5 if j==3 else 0)
        ref(at,'held')
        if j<4:ends.append(stop);continue
        b=stop+[-10,0,10,0][(j+i)%4]
        if j==4:
            strike(b,[.055,.10,.17,.25][i%4]);ref(b,'end_noise')
        elif j==5:
            tone(b,260,f*1.71,50,7,.13);ref(b,'end_new')
        else:
            tone(b,260,f,65,6,.17);ref(b,'end_same')
    at=9200+shift
    for hz in [f,f*1.44,f*2.16]:tone(at,400,hz,50,6,.09)
    ref(at,'unison')
    gap=[30,40,45,50,60,70,80,100][i]
    for j in range(6):
        at=10300+shift+j*gap
        strike(at,.20 if j%2==0 else .09);ref(at,'rapid')
    check(np.isfinite(x).all() and max(abs(x))<1,'signal bounds')
    return x,dict(i=i,gap=gap,fade=fade,shift=shift,events=events,ends=ends)
def freeze():
    O.mkdir(exist_ok=True);W.mkdir(exist_ok=True)
    verify(read(d.O/'seal.json'))
    upstream={k:v for k,v in read(R/'outputs/Dettato-01-cpu/lock.json').items() if '/weights/dettato/' in k}
    verify(upstream)
    files=[Path(__file__),H/'protocol.md',H/'rule11.py',d.O/'seal.json',M/'d04/infer.py',
           *(R/'work/dettato-01/code/src/dettato').rglob('*.py')]
    for i in range(8):
        p=W/f's{i}.npy';v,r=generate(i)
        if not p.exists():np.save(p,v)
        check(np.array_equal(np.load(p),v),'immutable')
        write(W/f'ref{i}.json',r)
        files.extend([p,W/f'ref{i}.json'])
    write(O/'plan.json',{**upstream,**lock(files)})

def run():
    import infer as old
    verify(read(O/'plan.json'))
    check(old.free()>=4.3,'memory guard')
    usage=dict(min_free=old.free(),peak=0.)
    done=threading.Event()
    threading.Thread(target=old.monitor,args=(done,usage),daemon=True).start()
    os.environ.update(HF_HUB_OFFLINE='1',CUDA_VISIBLE_DEVICES='-1',DETTATO_WEIGHTS=str(R/'work/dettato-01/weights'))
    sys.path.insert(0,str(R/'work/dettato-01/code/src'))
    import torch
    from dettato.transcriber import Transcriber
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    old.trim();tr=Transcriber.from_pretrained('cpu');old.trim()
    for i in range(8):
        f=W/f'm{i}.npz';rec=W/f'm{i}.json'
        if rec.exists():
            check(read(rec)['sha']==sha(f),'checksum');continue
        x=np.load(W/f's{i}.npy');t=time.perf_counter()
        with torch.no_grad():maps,_=tr.run(x,hop_frac=.25,batch=1)
        if not f.exists():
            tmp=f.with_suffix('.pending.npz')
            np.savez(tmp,onset=maps['onset'],onset2=maps['onset2']);tmp.rename(f)
        with np.load(f) as c:check(all(np.array_equal(c[k],maps[k]) for k in c.files),'roundtrip')
        write(rec,dict(sha=sha(f),elapsed=time.perf_counter()-t,**usage))
        print(i,round(time.perf_counter()-t,1),round(usage['min_free'],2),flush=True)
        old.trim()
    done.set()
    write(O/'cache.json',lock([W/f'm{i}.{ext}' for i in range(8) for ext in ['json','npz']]))
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='cpu':run()
