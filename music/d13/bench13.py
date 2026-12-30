"""D13/14 independent non-melodic acoustic fixtures and frozen CPU inference."""
from pathlib import Path
import sys,hashlib
import numpy as np
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H.parent/'d11'))
import signals11 as old
from signals11 import read,write,lock,verify,sha,check,table,R,M,d
import rule11
O=R/'outputs/D13';Z=R/'outputs/D14';W=R/'work/D13'

def fixture(i):
    rng=np.random.default_rng(13189+i)
    x=np.zeros(320000,'f');perc=np.zeros_like(x)
    events=[];ends=[]
    def rand(n):return int(rng.integers(n))
    def event(t,kind):events.append(dict(ms=t,kind=kind))
    def note(at,dur,f,amp,attack,fade,harmonic=True):
        begin=64000+16*at;t=np.arange(16*dur)/16000
        y=np.sin(2*np.pi*f*t+rng.uniform(0,6))
        if harmonic:y+=.45*np.sin(6*np.pi*f*t)+.19*np.sin(10*np.pi*f*t)
        env=np.minimum(1,t*1000/attack)*np.minimum(1,(dur-t*1000)/fade)
        x[begin:begin+len(t)]+=amp*env*y
    def drum(at,level):
        t=np.arange(400)/16000
        noise=rng.normal(0,1,len(t))
        b=(np.sin(2*np.pi*(171*t-1420*t*t))+.45*noise)*np.exp(-t*230)
        start=64000+16*at
        perc[start:start+len(t)]+=level*b
    f=[129,198,264,320,430,520,596,718][i]
    for j in range(6):
        a=210+880*j+rand(33)
        dur=478+rand(80)
        note(a,dur,f,.22,[1,5,14,30][(i+j)%4],[2,6,10,16,24][(i+2*j)%5],(i+j)%3>0)
        event(a,'tone_fast' if (i+j)%4<2 else 'tone_slow')
        if j%2==0:ends.append(a+dur)
        else:
            t=a+dur+[-16,-8,0,8,16][(i+j)%5]
            v=[.024,.060,.18][j//2]
            drum(t,v);event(t,['end_weak','end_mid','end_loud'][j//2])
    a=5640+rand(37)
    note(a,1310,f,.16,8,24)
    event(a,'bed')
    for j in range(8):
        t=a+110+142*j+rand(14)
        drum(t,[.035,.10,.22,.045][j%4])
        event(t,'bed_weak' if j%4 in (0,3) else 'bed_hit')
    at=7430+rand(50);gap=[30,35,40,48,55,65,75,90][i]
    for j in range(6):
        drum(at+gap*j,.12 if j%2 else .24);event(at+gap*j,'rapid')
    a=8550+rand(41)
    for j in range(6):
        t=a+j*101
        note(t,80,(1 if j%2 else 1.6)*f,.18,3,27,False);event(t,'alternating')
    a=9560+rand(31)
    for hz in [f*.83,f*1.25,f*1.89]:note(a,700,hz,.08,5,119,False)
    drum(a,.15);event(a,'unison')
    a=10900+rand(30);drum(a,.18);event(a,'isolated')
    x+=perc
    check(np.max(np.abs(x))<1 and np.isfinite(x).all(),'headroom')
    return x,perc,dict(id=i,events=events,ends=ends,gap=gap)

def freeze():
    for p in [O,Z,W]:p.mkdir(exist_ok=True)
    verify(read(R/'outputs/D11/seal.json'))
    files=[H/'protocol.md',H/'predict13.py',Path(__file__),R/'outputs/D11/seal.json']
    for i in range(8):
        x,y,z=fixture(i)
        for name,v in [('s',x),('drum',y)]:
            p=W/f'{name}{i}.npy'
            if not p.exists():np.save(p,v)
            check(np.array_equal(v,np.load(p)),'immutable')
            files.append(p)
        p=W/f'ref{i}.json';write(p,z);files.append(p)
    model={k:v for k,v in read(R/'outputs/D11/plan.json').items() if k.startswith('work/dettato-01/') or k.endswith('d04/infer.py')}
    verify(model)
    write(O/'plan.json',{**lock(files),**model})
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='cpu':
        # Only reuse the D11 CPU runner. Input/output roots belong to D13.
        old.W=W;old.O=O;old.run()
