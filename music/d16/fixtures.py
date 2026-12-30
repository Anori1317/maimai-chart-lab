"""Original timed pulse trains. Decisions never call a reference chart."""
from prepare16 import *
from rhythm import estimate,segment,protect,circular,GRIDS
def event(t,weight=1,kind='M'):
    return dict(f=int(round(t/10))-int(kind!='P'),src=kind,score=weight)
def beats(bpm,phase,duration=12000):
    p=60000/bpm;quarter=np.arange(phase,duration,p)
    return [event(v,1,'D') for v in quarter]+[event(v+p/2,.37,'M') for v in quarter if v+p/2<duration]
def cases():
    out=[]
    for grid in GRIDS:
        bpm=144;phase=80;unit=240000/bpm/grid
        ref=[phase+i*unit for i in range(16)]
        times=[10*round((t+[3,-6,5,-3,6,-4][j%6])/10) for j,t in enumerate(ref)]
        out.append((str(grid),bpm,phase,ref,times,beats(bpm,phase)))
    phase=80;bpm=120;bk=beats(bpm,phase)
    vals=[phase+i*500+s for i in range(6) for s in [0,310]]+[3080]
    out.append(('swing',bpm,phase,vals,vals,bk))
    vals=[203,577,959,1080,1727,1893,2901,3710]
    vals=[10*round(v/10) for v in vals]
    out.append(('sparse',bpm,phase,vals,vals,bk))
    vals=[90,330,570,830,930,1080,1340,1570,1830]
    out.append(('offgrid',bpm,phase,[80,330,580,830,930,1080,1330,1580,1830],vals,bk))
    changed=[event(t,1,'D') for t in list(range(80,6000,500))+list(range(6170,12000,500))]
    vals=list(range(90,6000,250))+list(range(6180,12000,250))
    out.append(('phase_change',bpm,phase,vals,vals,changed))
    ref=list(range(80,2080,250))+[2080+j*500/3 for j in range(12)]
    vals=[10*round((x+(-1)**j*6)/10) for j,x in enumerate(ref)]
    out.append(('switch',bpm,phase,ref,vals,bk))
    return out
def apply():
    out=[]
    for name,bpm,phase,ref,ts,bk in cases():
        clock=estimate(bk,bpm)
        q,phrases=segment(ts,clock)
        result=np.asarray([v['Q'] for v in q])
        check(len(q)==len(ref) and min(np.diff(result))>=30,'shape')
        out.append(dict(name=name,phase_error=float(circular(clock['phase']-phase,clock['beat'])),
                      weak=[i for i,v in enumerate(clock['blocks']) if v['weak']],
                      before=float(np.mean(abs(np.array(ts)-ref))),after=float(np.mean(abs(result-ref))),
                      grids=[p['grid'] for p in phrases],moved=sum(r['delta']!=0 for r in q),rows=q))
    return out
def freeze():
    verify(read(O/'engine-lock.json'))
    write(O/'rhythm-lock.json',lock([H/'protocol.md',H/'quantization.md',H/'rhythm.py',Path(__file__),O/'plan.json',
                                  H/'process16.py',M/'d13/predict13.py']))
if __name__=='__main__':
    freeze()
    data=apply()
    write(O/'fixtures.json',data)
    for z in data:print(z['name'],round(z['phase_error'],2),z['weak'],round(z['before'],2),round(z['after'],2),z['grids'],z['moved'])
