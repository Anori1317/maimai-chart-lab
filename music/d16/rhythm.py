"""D16: periodic audio votes, then a non-overlapping segmentation of onset times."""
from math import floor,ceil
from collections import Counter
import numpy as np
GRIDS=(8,12,16,24,32)
COST=(0,.04,.08,.19,.25)
def circular(x,p):
    return (x+p/2)%p-p/2

def votes(events):
    v={}
    for q in events:
        s=q['src']
        ms=q['f']*10+(10 if s in 'MD' else 0)
        v[s,ms]=max(v.get((s,ms),0.),q['score'])
    data=[]
    for src,w in [('M',1.),('D',1.4),('P',.7)]:
        subset=[(t,y) for (s,t),y in v.items() if s==src]
        if subset:
            cap=max(np.percentile([y for t,y in subset],90),1e-8)
            data.extend((t,w*min(1,y/cap)) for t,y in subset)
    return np.asarray(data,dtype=float).reshape(-1,2)

def estimate(events,bpm,duration=12000):
    beat=60000/bpm
    phases=np.arange(round(beat))*beat/round(beat)
    obs=votes(events)
    def profile(t):
        y=np.zeros(len(phases))
        if len(t):
            dt=t[:,0,None]-phases
            for k,w in [(1,1.),(2,.45),(3,.25),(4,.25)]:
                y+=w*np.sum(t[:,1,None]*np.exp(-.5*(circular(dt,beat/k)/13)**2),axis=0)
        return y
    y=profile(obs)
    k=int(y.argmax());phase=float(phases[k])
    sep=np.abs(circular(phases-phase,beat))>max(30,beat*.12)
    level=float(y[k]);med=float(np.median(y))
    contrast=float((level-med)/max(med,1e-10))
    margin=float((level-max(y[sep]))/max(level,1e-10))
    blocks=[]
    # Always give the last partial block a full observation interval where possible.
    for j in range(ceil(duration/(4*beat))):
        a=j*4*beat;b=min(a+4*beat,duration)
        obs_start=max(0,b-4*beat)
        local=obs[(obs[:,0]>=obs_start)&(obs[:,0]<b)]
        yc=profile(local)
        m=int(yc.argmax());shift=float(circular(phases[m]-phase,beat))
        ratio=float(yc[k]/max(yc[m],1e-12))
        caution=contrast<=.12 or len(local)<3 or (abs(shift)>25 and ratio<.80)
        blocks.append(dict(start=a,stop=b,observed_from=obs_start,n=len(local),shift=shift,ratio=ratio,weak=caution))
    return dict(beat=beat,phase=phase,margin=margin,contrast=contrast,votes=len(obs),blocks=blocks)

def swung(t,beat):
    locked=set()
    for j in range(len(t)-4):
        spans=[t[j+2]-t[j],t[j+4]-t[j+2]]
        if max(abs(s-beat) for s in spans)>min(.1*beat,32):continue
        r=[(t[k+1]-t[k])/(t[k+2]-t[k]) for k in (j,j+2)]
        if all(.57<=v<=.72 for v in r) or all(.28<=v<=.43 for v in r):locked.update(range(j,j+5))
    return locked

def snap(t,unit,phase):
    return phase+floor((t-phase)/unit+.5)*unit
def protect(q,duration):
    for v in q:
        if v['Q']<0 or v['Q']>=duration or abs(v['Q']-v['A'])>24:
            v.update(Q=v['A'],reason='boundary')
    while True:
        bad=set()
        for i in range(1,len(q)):
            if q[i]['Q']-q[i-1]['Q']<30:bad.update((i-1,i))
        if not bad:break
        if all(q[i]['Q']==q[i]['A'] for i in bad):raise ValueError('input collision')
        for i in bad:
            if q[i]['Q']!=q[i]['A']:q[i].update(Q=q[i]['A'],reason='collision')
    for v in q:v['delta']=v['Q']-v['A']
    return q

def segment(times,clock,duration=12000):
    t=list(map(int,times));n=len(t)
    if not all(0<=a<duration for a in t) or any(b-a<30 for a,b in zip(t,t[1:])):raise ValueError('positions')
    beat=clock['beat'];phase=clock['phase']
    sw=swung(t,beat)
    q=[]
    for i,a in enumerate(t):
        b=int(a//(4*beat))
        weak=clock['blocks'][b]['weak']
        reason='phase' if weak else ('swing' if i in sw else 'isolated')
        q.append(dict(A=a,Q=a,ideal=None,grid=None,phrase=None,reason=reason,block=b))
    # dp[j] stores the best complete segmentation ending before j.
    dp=[0.]*(n+1);path=[None]*(n+1)
    for i in range(n):
        if dp[i]>dp[i+1]+1e-10:dp[i+1]=dp[i];path[i+1]=None
        if q[i]['reason'] not in ('isolated','offgrid'):continue
        possible=False
        for grid,cost in zip(GRIDS,COST):
            unit=4*beat/grid;tol=min(22,.26*unit)
            ok=[];evidence=0;links=0;dense=0
            for j in range(i,min(i+20,n)):
                if q[j]['reason'] in ('phase','swing') or (j>i and t[j]-t[j-1]>1.5*beat):break
                ideal=snap(t[j],unit,phase);err=abs(ideal-t[j])
                if err>tol:
                    if j==i:break
                    continue
                possible=True
                if ok:
                    last,prev=ok[-1]
                    if ideal<=prev+.1:break
                    if last==j-1 and abs((t[j]-t[last])-(ideal-prev))<=min(32,.42*unit):
                        links+=1
                        if abs(ideal-prev-unit)<.1:dense+=1
                ok.append((j,ideal));evidence+=1-cost-.25*(err/tol)**2
                span=j-i+1;miss=span-len(ok)
                if len(ok)<3 or miss>span//4 or links<2:continue
                if grid>=24 and (len(ok)<4 or dense<2):continue
                value=dp[i]+evidence-1.6-.25*miss
                if value>dp[j+1]+1e-10:
                    dp[j+1]=value;path[j+1]=(i,grid,list(ok))
        if not possible:q[i]['reason']='offgrid'
    j=n;pieces=[]
    while j:
        elem=path[j]
        if elem is None:j-=1
        else:pieces.append((j,elem));j=elem[0]
    phrases=[]
    for group,(stop,(i,grid,ok)) in enumerate(reversed(pieces),1):
        phrases.append(dict(no=group,first=i,last=stop-1,grid=grid,n=len(ok)))
        for k in range(i,stop):q[k].update(phrase=group,reason='outlier')
        for k,ideal in ok:
            v=int(5*floor(ideal/5+.5))
            q[k].update(Q=v,ideal=ideal,grid=grid,reason='already' if v==t[k] else 'moved')
    return protect(q,duration),phrases

