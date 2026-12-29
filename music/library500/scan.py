from allow import *
import subprocess,shutil,os
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.fft import rfft

def cli(cmd,**kwargs):
    return subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,**kwargs).stdout

def validated(p,n):
    q=ROOT/p['path']/n
    if q.resolve()!=q.absolute() or not q.is_file() or sha(q)!=p['hashes'][n]:
        raise ValueError('pair changed or redirected: '+p['id'])
    return q

def parse(a):
    data=[]
    fields={}
    for p in a['projects']:
        text=validated(p,PAIR[0]).read_text('utf-8-sig')
        sid=p['id']
        h=dict(re.findall(r'^&([a-zA-Z0-9_]+)=([^\r\n]*)',text,re.M))
        title=h['title']
        assert h['shortid'].zfill(6)==sid
        fields[sid]=dict(title=re.sub(r'^\[(?:SD|DX)\]\s*','',title).strip(),artist=h.get('artist',''),
            genre=h.get('genre',''),version=h.get('version',''),bpm=float(h['wholebpm']),
            offset=float(h['first']),format='SD' if title.startswith('[SD]') else 'DX')
        data.append(dict(id=sid,text=text))
    out=json.loads(cli(['node',HERE/'parse.mjs'],input=json.dumps(data).encode()))
    assert [(q['id'],q['slot']) for q in out]==[(a['id'],s) for a in data for s in (4,5,6)]
    return fields,out

def decode(path):
    return cli(['ffmpeg','-nostdin','-v','error','-xerror','-i',path,'-map','0:a:0','-ac','1',
                '-ar','16000','-f','s16le','-'])

def signal(x):
    # 25 ms centered analysis, 5 ms hop. Positive log-spectral change.
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,(200,200)),400)[::80]
    window=np.hanning(400).astype('f')
    flux=[]
    bands=[]
    prev=None
    for i in range(0,len(frames),1024):
        z=np.log1p(10*np.abs(rfft(frames[i:i+1024]*window,axis=1)))
        delta=np.diff(z,axis=0,prepend=z[:1] if prev is None else prev)
        prev=z[-1:]
        flux.append(np.maximum(0,delta).mean(1))
        bands.append(np.add.reduceat(z,[1,4,8,16,32,48,72,112],axis=1))
    f=gaussian_filter1d(np.concatenate(flux),1.2)
    y=np.vstack(bands)
    y=y[:len(y)//10*10].reshape(-1,10,8).mean(1)
    y-=gaussian_filter1d(y,10,axis=0)
    y=np.clip(y/(y.std(0)+1e-6),-3,3)
    return f,y

def alignment(t,f):
    # Seconds split by occupied span, not by event count.
    lags=np.arange(-100,101)
    part=np.minimum(2,((t-t[0])*3/max(t[-1]-t[0],.001)).astype(int))
    out=[]
    for i in range(3):
        idx=np.rint(t[part==i]*200).astype(int)
        idx=idx[(idx>=100)&(idx<len(f)-100)]
        if len(idx)<20:
            out.append(dict(n=len(idx),lag_ms=None,z=None,flag='sparse'))
            continue
        scores=f[idx[:,None]+lags].mean(0)
        center=np.flatnonzero(abs(lags)<=12)
        j=center[np.argmax(scores[center])]
        bg=scores[abs(lags)>12]
        z=float((scores[j]-bg.mean())/(bg.std()+1e-8))
        lag=int(lags[j]*5) if z>=1.5 else None
        out.append(dict(n=len(idx),lag_ms=lag,z=round(z,4),
                        flag='weak' if lag is None else 'offset' if abs(lag)>35 else 'ok'))
    l=[a['lag_ms'] for a in out if a['lag_ms'] is not None]
    return dict(parts=out,drift=bool(l and max(l)-min(l)>35))

def scan(p,fields,charts):
    raw=decode(validated(p,PAIR[1]))
    assert raw and len(raw)%2==0
    pcm=hashlib.sha256(raw).hexdigest()
    if p.get('pcm'):
        assert pcm==p['pcm']
    x=np.frombuffer(raw,'<i2').astype('f')/32768
    sec=len(x)/16000
    f,y=signal(x)
    times=[]
    for q in charts:
        if q['status']!='ok':
            continue
        t=np.asarray(q.pop('times'))
        d=np.diff(t)*1000
        flags=[]
        if q['first']<0 or q['end']>sec:flags.append('outside')
        if q['offset']!=fields['offset']:flags.append('offset_header')
        if not re.fullmatch(r'\d+(\.\d+)?',q['level']):flags.append('level')
        bpm=q.pop('bpmSteps')
        q.update(bpms=sorted(set(v for _,v in bpm)),changes=sum(u[1]!=v[1] for u,v in zip(bpm,bpm[1:])),
                 first_bpm=bpm[0][1],errors=flags,ioi=np.histogram(d,[0,40-1e-5,80-1e-5,125-1e-5,np.inf])[0].tolist(),
                 alignment=alignment(t,f))
        if q['changes']:q['tempo_map']=bpm
        times.extend(t)
    union=np.unique(np.round(times,6))
    return dict(**p,**fields,seconds=sec,pcm_sha=pcm,charts=charts,
                alignment=alignment(union,f) if len(union) else None),y

def main(smoke):
    a=check()
    fields,charts=parse(a)
    print(Counter((r['slot'],r['status']) for r in charts),flush=True)
    base=OUT/'cache'
    base.mkdir(exist_ok=True)
    files=[HERE/'parse.mjs',HERE/'scan.py',REPO/'src/timeline.mjs',HERE/'allow.py',OUT/'allow.json']
    sig={str(p.relative_to(ROOT)):sha(p) for p in files}
    if not (base/'lock.json').exists():write(base/'lock.json',sig)
    assert read(base/'lock.json')==sig
    for i,p in enumerate(a['projects']):
        if smoke and i not in [0,34]: continue
        sid=p['id']
        f=base/(sid+'.json')
        if f.exists():
            assert read(f)['fingerprint']==sha(f.with_suffix('.npy'))
            continue
        result,feat=scan(p,fields[sid],[q for q in charts if q['id']==sid])
        np.save(f.with_suffix('.npy'),feat)
        write(f,dict(**result,fingerprint=sha(f.with_suffix('.npy'))))
        if smoke or (i+1)%20==0:print(i+1,sid,result['alignment'],flush=True)
    print('done',smoke)

if __name__=='__main__':
    main(sys.argv[1]=='smoke')
