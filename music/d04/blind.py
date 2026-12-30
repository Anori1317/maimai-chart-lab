"""Freeze time/score proposals. No chart, reference points or M3 match outcomes."""
from scope import *
import numpy as np

def unique(t,v):
    best={}
    for time,score in zip(t,v):
        if 0<=time<12:best[float(time)]=max(float(score),best.get(float(time),-np.inf))
    return np.array(sorted(best.items()),float).reshape(-1,2)

def raw(cache):
    z=np.hstack([cache['onset'],cache['onset2']])
    valid=(z[1:-1]>z[:-2]) & (z[1:-1]>=z[2:]) & (z[1:-1]>0)
    pk=np.where(valid,z[1:-1],0.)[199:799]
    thresholds=np.r_[np.full(88,.25),np.full(88,.30)].astype(pk.dtype)
    times=np.arange(600)/50.
    def fold(a):
        v=a.max(1)
        return np.column_stack([times[v>0],v[v>0]])
    return fold(pk),fold(np.where(pk>=thresholds,pk,0))

def models(cache):
    d,dt=raw(cache)
    out=dict(Dall=d,D0=dt)
    for k in ['Dn','D1','D2']:
        out[k]=unique(cache[k+'_onset']-4,cache[k+('_score' if k=='D2' else '_conf')])
    return out

def joint(full,th,d):
    m=full[full[:,1]>=th]
    options=[]
    for t,s in full[(full[:,1]<th)&(full[:,1]>=th-.15)]:
        left=np.searchsorted(m[:,0],t)
        if left==0 or left==len(m):continue
        a,b=t-m[left-1,0],m[left,0]-t
        if min(a,b)<.05-1e-9 or max(a,b)>.25+1e-9:continue
        v=d[abs(d[:,0]-t)<=.020000001,1].max(initial=0)
        if v>=.4:options.append((s*v,t,s))
    if not options:return m.copy()
    _,t,s=min(options,key=lambda u:(-u[0],u[1]))
    return np.insert(m,np.searchsorted(m[:,0],t),[t,s],axis=0)

def top(p,k):
    return p[np.sort(np.argsort(-p[:,1],kind='stable')[:k])]

def propose(x,key,cache):
    sid=x['id']
    th=x['slots'][key]
    peaks=np.load(F/f'augmented-{sid}-{key}.npy',allow_pickle=False)
    full=unique(peaks[:,0]-x['start'],peaks[:,1])
    natural={'Mall':full,'M':full[full[:,1]>=th],**models(cache)}
    natural['J']=joint(full,th,natural['D0'])
    k=min(len(natural[name]) for name in ['M','D0','Dn','D1','D2'])
    check(k>0,'empty matched budget')
    result={'natural':natural}
    for mode,budget in [('equal',k),('Mbudget',len(natural['M']))]:
        result[mode]={q:top(p,budget) for q,p in natural.items() if q!='J'}
    for name,methods in result.items():
        for q,p in methods.items():
            check((name!='equal' or len(p)==k) and np.isfinite(p).all() and (np.diff(p[:,0])>0).all(),'budget/time')
    return {name:{q:p.tolist() for q,p in m.items()} for name,m in result.items()}

def main():
    items=plan()
    verify(read(O/'infer-lock.json'));verify(read(O/'cached.json'))
    outputs={}
    for x in items:
        f=W/(x['id']+'.npz')
        check(sha(f)==read(f.with_suffix('.json'))['sha'],'maps')
        with np.load(f,allow_pickle=False) as cache:
            for slot in x['slots']:
                outputs[x['id']+'-'+slot]=propose(x,slot,cache)
    write(W/'proposals.json',outputs)
    write(O/'prediction-lock.json',lock([Path(__file__),W/'proposals.json',O/'plan.json',O/'infer-lock.json',O/'cached.json']))
    print('charts',len(outputs),'K',sum(len(v['equal']['M']) for v in outputs.values()),'M',sum(len(v['natural']['M']) for v in outputs.values()))
if __name__=='__main__':main()
