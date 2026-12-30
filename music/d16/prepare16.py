"""Only take six locked audio sources. BPM is metadata. No input chart parsing."""
import sys,os,time,threading
from pathlib import Path
import numpy as np
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H.parent/'d10'))
import detect as d
from detect import read,write,verify,lock,sha,rel,check,R,M,D,table
from scope import rows
O=R/'outputs/D16';W=R/'work/D16';REG=R/'outputs/扩库-03-v2'
IDS='011911 010535 011878 011992 011991 011673'.split()
weight=R/'work/torch/hub/checkpoints/955717e8-8726e21a.th'
def novelty(audio):
    # 10 ms grid. Chunked Hann spectra.
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(audio,256),512)[::160]
    win=np.hanning(512).astype('f')
    bands=[]
    for i in range(0,len(frames),1000):
        y=frames[i:i+1000]*win
        s=np.log1p(np.abs(np.fft.rfft(y,axis=1))*8)
        bands.append(s.astype('f'))
    z=np.vstack(bands)
    return np.r_[0.,0.,np.maximum(z[2:]-z[:-2],0).mean(1)]
def strength(x,bpm):
    # Correlation at periodic lags, linear interpolation for fractional frames.
    y=np.convolve(x,[.2,.6,.2],'same')
    y=y-y.mean()
    ac=np.correlate(y,y,'full')[len(y)-1:]
    ac=ac/(ac[0]+1e-12)
    bpm=np.atleast_1d(bpm)
    return np.mean([np.interp(6000*k/bpm,np.arange(len(y)),ac) for k in [1,2,4]],axis=0)
def scan(x,bpm):
    grid=bpm*np.linspace(.95,1.05,101)
    v=strength(x,grid);i=int(np.argmax(v))
    return dict(peak=round(float(grid[i]),3),at=float(v[50]),best=float(v[i]))
def choose(audio,bpm):
    f=novelty(audio)
    n=len(audio)//16000
    levels=np.sqrt((audio[:n*16000].reshape(n,-1)**2).mean(1))
    typical=np.median(levels)
    candidates=[]
    for a in range(4,n-15,3):
        if not .2*n<=a+6<=.8*n:continue
        l=levels[a:a+12]
        if min(l)<max(.002,typical*.28):continue
        z=f[a*100:(a+12)*100]
        s=float(strength(z,bpm)[0])
        halves=[float(strength(h,bpm)[0]) for h in np.split(z,2)]
        value=.65*s+.35*min(halves)-.06*abs(np.log((np.mean(l)+1e-9)/typical))
        candidates.append(dict(start=a,score=float(value),min_rms=float(min(l)),ratio=float(np.mean(l)/typical)))
    check(candidates,'silent')
    sel=max(candidates,key=lambda q:(q['score'],-q['start']))
    a=sel['start'];z=f[a*100:(a+12)*100]
    audit=[scan(h,bpm) for h in (z,z[:600],z[600:])]
    ok=audit[0]['at']>.08 and all(abs(t['peak']/bpm-1)<=.02 or t['best']-t['at']<.06 for t in audit)
    return a,dict(speed=audit,stable=bool(ok),selected=sel,windows=candidates)
def freeze():
    for folder in [W,O]:folder.mkdir(exist_ok=True)
    pinned=read(D/'seal.json')
    files={rel(D/n):pinned[rel(D/n)] for n in ['jobs.json','split.csv']}
    verify(files)
    ids={z['id']:z['group'] for z in rows(D/'split.csv') if z['partition']=='train' and z['format']=='DX'}
    excluded={s[2:] for s in read(M.parent/'protocols/v7-split.json')['sealed']}
    seen={ids[x['id']] for s in ['D08','D10'] for x in read(R/f'outputs/{s}/plan.json')['items']}
    jobs={z['id']:z for z in read(D/'jobs.json')['active'] if z['id'] in IDS}
    aliases={q['base'][1:]:q['group'] for q in rows(REG/'registered/aliases.csv')}
    meta={q['id']:q for q in rows(REG/'audit/projects.csv') if q['id'] in IDS}
    items=[];audit={}
    check(len({ids[i] for i in IDS})==len({jobs[i]['pcm'] for i in IDS})==6,'group')
    for i in IDS:
        z=jobs[i];g=ids[i]
        check(i[2:] not in excluded and g not in seen and aliases[i[2:]]==z['group']==g,'partition')
        check(all(z[k]==meta[i][k] for k in ['track_sha','pcm','group','path','format']),'library')
        path=R/z['path']/'track.mp3'
        check(path.resolve()==path.absolute() and path.is_relative_to(R) and sha(path)==z['track_sha'],'audio')
        files[rel(path)]=z['track_sha']
        bpm=float(z['bpm'])
        a,q=choose(d.mono(path),bpm)
        print(i,z['title'],bpm,a,q['stable'],[(t['peak'],round(t['at'],2)) for t in q['speed']],flush=True)
        audit[i]=q
        items.append(dict(id=i,group=g,title=z['title'],bpm=bpm,start=a,sha=z['track_sha'],path=rel(path)))
    check(all(v['stable'] for v in audit.values()),'review tempo')
    write(O/'windows.json',audit)
    weights={k:v for k,v in read(R/'outputs/Dettato-01-cpu/lock.json').items() if 'weights/dettato/' in k}
    files.update(weights)
    files.update(lock([Path(__file__),H/'protocol.md',O/'windows.json',REG/'registered/aliases.csv',REG/'audit/projects.csv',
              M/'d08/cpu.py',M/'d04/infer.py',M/'d10/detect.py',M/'d13/predict13.py',M/'extract.py',
              *(R/'work/dettato-01/code/src/dettato').rglob('*.py')]))
    files[rel(weight)]='8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4'
    verify(files)
    write(O/'plan.json',dict(items=items,hashes=files))
def plan():
    q=read(O/'plan.json');verify(q['hashes']);return q['items']
if __name__=='__main__':freeze()
