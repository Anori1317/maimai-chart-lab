"""Audio-only, integer centiseconds. Never parse an input chart."""
import sys,hashlib,itertools,subprocess,math
from pathlib import Path
H10=Path(__file__).resolve().parent
sys.path.insert(0,str(H10.parent/'d04'))
from scope import R,D,S as F,M,read,write,verify,sha,rel,lock,check,table
import numpy as np
O=R/'outputs/D10';W=R/'work/D10';S=R/'outputs/D04'
def freeze():
    from scope import rows
    pred=read(S/'prediction-lock.json')
    files={rel(p):pred[rel(p)] for p in (S/'plan.json',S/'cached.json')}
    files[rel(D/'split.csv')]=read(D/'seal.json')[rel(D/'split.csv')]
    verify(files)
    all04=read(S/'plan.json');items=[]
    ok={q['id']:q['group'] for q in rows(D/'split.csv') if q['format']=='DX' and q['partition']=='train'}
    banned={s[2:] for s in read(M.parent/'protocols/v7-split.json')['sealed']}
    receipts=read(S/'cached.json')
    for x in all04['items']:
        i=x['id']
        check(i[2:] not in banned and ok[i]==x['group'],'allowlist')
        p=(R/x['path']).resolve()
        check(p.is_relative_to(R) and p.name=='track.mp3','path')
        f=R/'work/D04'/(i+'.json')
        check(sha(f)==receipts[rel(f)],'D04 receipt')
        files[rel(f)]=receipts[rel(f)]
        files[rel(f.with_suffix('.npz'))]=read(f)['sha']
        k=rel(F/(i+'-stems.npy'));files[k]=all04['hashes'][k]
        files[rel(p)]=x['sha']
        items.append(dict(id=i,title=p.parent.name.split(' ',1)[1],start=x['start'],path=rel(p),project='D10-'+i))
    check(len(set(x['id'] for x in items))==len(items)==10,'windows')
    files.update(lock([Path(__file__),H10/'protocol.md',M/'extract.py',H10/'build.py',H10/'parse10.mjs',
                       R/'early/outputs/MiaCode-MCP/server.mjs',M.parent/'src/timeline.mjs']))
    verify(files)
    write(O/'plan.json',dict(items=items,hashes=files))
    return items

def pitch(on,slot):
    gate=np.array([.25,.30],dtype=on.dtype)[slot-1]
    z=on[1:-1]
    i,k=np.nonzero((z>on[:-2])&(z>=on[2:])&(z>=gate))
    return [dict(f=2*(int(t)+1)-400,src='P',score=float(z[t,key]),key=int(key)+21,lane=slot) for t,key in zip(i,k)]

def trans(flux,env,src):
    signal=np.asarray(flux,float)
    floor=max(.025,.20*np.quantile(signal,.95))
    noise=.02*np.quantile(env,.95)
    out=[]
    for i in range(400,1602):
        v=signal[i]
        if v<floor or v<=signal[i-1] or v<signal[i+1]:continue
        block=signal[i-25:i+26]
        m=np.median(block);mad=np.median(abs(block-m))
        if v<=m+2.5*mad or v<1.35*m:continue
        amp=max(env[i-2:i+3])
        if amp<=noise or (amp<1.08*np.median(env[i-5:i-2]) and v<2*m):continue
        out.append(dict(f=i-401,src=src,score=float(v)))
    return out

def mix(audio):
    # Reproduce extract.bands positive mean flux, centered 32 ms Hann.
    x=audio/(np.std(audio)+1e-7)
    f=np.lib.stride_tricks.sliding_window_view(np.pad(x,256),512)[::160]
    v=np.log1p(np.abs(np.fft.rfft(f*np.hanning(512).astype('f'),axis=1)).astype('f'))
    flux=np.maximum(v[2:,1:]-v[:-2,1:],0).mean(1)
    return trans(np.r_[0.,0.,flux],np.sqrt(np.mean(audio.reshape(-1,160)**2,axis=1)),'M')

def merge(events):
    clusters=[]
    for q in sorted((q for q in events if 0<=q['f']<1200),key=lambda x:x['f']):
        if not clusters or q['f']-clusters[-1][0]['f']>2:clusters.append([])
        clusters[-1].append(q)
    return clusters

def detect(x,audio):
    cache=R/'work/D04'/(x['id']+'.npz')
    with np.load(cache) as z:
        events=pitch(z['onset'],1)+pitch(z['onset2'],2)
        notes=[]
        for a,b,k,s,c in zip(*(z['D1_'+n] for n in ['onset','offset','pitch','slot','conf'])):
            if b>4 and a<16:
                notes.append(dict(begin=float(a-2),end=float(b-2),key=int(k),lane=int(s),score=float(c),
                    long=int(b-a>=.4-1e-9),edge=int(a<.02 or b>=19.98)))
    j=(x['start']-4)*100
    drum=np.load(F/(x['id']+'-stems.npy'),mmap_mode='r')[j:j+2000,0]
    events+=mix(audio)+trans(drum[:,4],np.expm1(drum[:,6])/100,'D')
    clusters=merge(events)
    points=[];evidence=[]
    for n,cluster in enumerate(clusters):
        sources=''.join(sorted(set(q['src'] for q in cluster)))
        f=cluster[0]['f']
        points.append(dict(frame=f,sec=(f+200)/100,original=(x['start']*100+f)/100,button=n%8+1,
               src=sources,count=len(cluster),weak=int(sources=='P' and max(q['score'] for q in cluster)<.4)))
        evidence.extend(dict(tap=n+1,**q) for q in cluster)
    check(len(evidence)==sum(0<=q['f']<1200 for q in events),'missing evidence')
    check(all(b['frame']-a['frame']>2 for a,b in zip(points,points[1:])),'separation')
    return points,notes,evidence

def ff(args,data=None):
    return subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror',*map(str,args)],input=data,
             stdout=subprocess.PIPE,check=True,timeout=60).stdout
def mono(path):
    return np.frombuffer(ff(['-protocol_whitelist','file','-f','mp3','-i',path,'-ac','1','-ar','16000','-f','f32le','-']),'<f4')
def material(x):
    a=x['start']-4
    wav=mono(R/x['path'])[a*16000:(a+20)*16000]
    receipt=read(R/'work/D04'/(x['id']+'.json'))
    check(hashlib.sha256(wav.tobytes()).hexdigest()==receipt['input_sha'],'D04 exact audio')
    return wav

