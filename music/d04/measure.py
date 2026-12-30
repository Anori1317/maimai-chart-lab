"""Post-lock scoring of proposals against historical chart events. No model loading."""
from scope import *
sys.path.insert(0,str(M))
import groups
import numpy as np
from collections import Counter,defaultdict
from sklearn.metrics import average_precision_score

def ratio(a,b):return a/b if b else None
def pack(rr):return np.array(rr,dtype=float).reshape(-1,2)
def near(t,p,tol=.025):
    return np.flatnonzero(abs(p[:,0]-t)<=tol+1e-9)
def strongest(t,p,tol=.025):
    return p[near(t,p,tol),1].max(initial=0.)
def cause(t,n,idx):
    if idx>=0:return 'hit'
    if len(near(t,n['D1'])):return 'occupied'
    if len(near(t,n['Dn'])):return 'nms'
    if len(near(t,n['D0'])):return 'refine_or_boundary'
    if strongest(t,n['Dall'])>=.05:return 'below'
    if len(near(t,n['D0'],.05)) or len(near(t,n['D1'],.05)):return 'late_or_early'
    return 'no_clear_peak'

def voice(stems,start):
    # wide-band positive flux is column 4 of each Demucs stem in extract.separator
    a=stems[100*start:100*(start+12),:,4]
    check(a.shape==(1200,4),'stem timing')
    ranks=[]
    for b in a.T:ranks.append(np.searchsorted(np.sort(b),b,side='left')/len(b))
    ranks=np.array(ranks)
    def label(sec):
        v=ranks[:,abs(np.arange(1200)/100-sec)<=.025000001].max(axis=1)
        i,j=np.argsort(-v)[:2]
        if v[i]<.75:return 'weak'
        if v[i]-v[j]<=.05+1e-9:return 'mixed'
        return ['drums','bass','other','vocals'][i]
    return label

def reference(s,key,start):
    # D03 exact local labels, independently checked against frozen historical cases after prediction seal.
    path=R/'work/D03'/(s+'.json')
    check(sha(path)==read(D/'features.json')[s],'D03 labels')
    full=np.asarray(read(path)['labels'][key]['times'])
    old=next(a for a in read(S/'cases.json') if a['id']==s and str(a['slot'])==key)
    check(len(old['times'])==len(full) and np.allclose(full,old['times'],rtol=0,atol=1e-5),'labels '+s)
    full=np.asarray(old['times'])-start
    lo,hi=np.searchsorted(full,[0,12])
    rs=[(i-lo,j-lo) for i,j in groups.runs(full) if full[i]>=.025 and full[j+1]<12-.025]
    return full[lo:hi],rs,np.diff(full,prepend=-np.inf)[lo:hi]

def run_metrics(t,rs,p,idx):
    out=[]
    for i,j in rs:
        complete=bool((idx[i:j+1]>=0).all())
        exact=complete and idx[j]-idx[i]==j-i
        extras=int(np.sum((p>t[j]+.025)&(p<t[j+1]-.025)))
        out.append(dict(start=round(t[i],6),length=j-i+1,ioi=round((t[i+1]-t[i])*1000,2),
            passed=int(exact and not extras),complete=int(complete),clean=int(not extras),extras=extras))
    return out

def mark(t,rs,p):
    a,h=groups.assign(t,p[:,0])
    return a,h,run_metrics(t,rs,p[:,0],a)

def band(v):
    return ['lt40','40_80','80_125','ge125'][int(np.searchsorted([.04,.08,.125],v+1e-8,side='right'))]
def summarize(pred,reference,t,p):
    a,h,rs=pred;b,_,base=reference
    score=average_precision_score(h,p[:,1]) if h.any() else 0.
    hits=int(h.sum())
    added=int(((a>=0)&(b<0)).sum());lost=int(((a<0)&(b>=0)).sum())
    check(hits-int((b>=0).sum())==added-lost,'gain')
    delta=[r['passed']-q['passed'] for r,q in zip(rs,base)]
    gap=[r['clean']-q['clean'] for r,q in zip(rs,base)]
    return dict(ref=len(t),pred=len(p),hit=hits,fp=len(p)-hits,precision=ratio(hits,len(p)),recall=ratio(hits,len(t)),
        f1=ratio(2*hits,len(t)+len(p)),ap=float(score),ap_all=float(score)*hits/len(t),
        added=added,lost=lost,unique_fp=int(sum(not len(near(q,t[:,None])) for q in p[~h,0])),
        duplicates=int(sum(len(near(q,t[:,None]))>0 for q in p[~h,0])),
        near20=int((np.diff(p[:,0])<.02-1e-9).sum()),runs=len(rs),
        passed=sum(q['passed'] for q in rs),complete=sum(q['complete'] for q in rs),clean=sum(q['clean'] for q in rs),
        extras=sum(q['extras'] for q in rs),repairs=delta.count(1),breaks=delta.count(-1),net=sum(delta),
        gap_break=gap.count(-1),gap_recover=gap.count(1))

def score():
    verify(read(O/'prediction-lock.json'))
    verify(read(O/'cached.json'))
    check(sha(D/'features.json')==read(D/'seal.json')[rel(D/'features.json')],'label lock')
    props=read(W/'proposals.json')
    charts=[];points=[];runrows=[];examples=[];windows=[]
    for x in plan():
        s=x['id'];start=x['start']
        stems=np.load(S/(s+'-stems.npy'),mmap_mode='r')
        label=voice(stems,start)
        with np.load(W/(s+'.npz')) as cache:
            def keyset(name):
                return {(float(t),int(p),int(l)) for t,p,l in zip(cache[name+'_onset'],cache[name+'_pitch'],cache[name+'_slot']) if 4<=t<16}
            base=keyset('D1');no=keyset('Dn')
            check(base<=no,'NMS')
            ins=cache['D2_inserted'][(cache['D2_onset']>=4)&(cache['D2_onset']<16)]
            windows.append(dict(id=s,fold=x['fold'],start=start,notes_nms=len(base),notes_no=len(no),suppressed=len(no-base),
                repaired=len(ins),inserted=int(ins.sum())))
        for key in x['slots']:
            t,rs,prev=reference(s,key,start)
            raw=props[s+'-'+key]
            n={k:pack(v) for k,v in raw['natural'].items()}
            meta=dict(id=s,fold=x['fold'],slot=key)
            marked={k:mark(t,rs,p) for k,p in n.items()}
            k0=len(raw['equal']['M'])
            for mode,methods in raw.items():
                for name,v in methods.items():
                    p=pack(v)
                    result=marked[name] if mode=='natural' else mark(t,rs,p)
                    ref=marked['M'] if mode!='equal' else mark(t,rs,pack(methods['M']))
                    charts.append(dict(**meta,mode=mode,method=name,K=k0 if mode=='equal' else len(n['M']) if mode=='Mbudget' else '',
                        **summarize(result,ref,t,p)))
                    if mode=='natural':
                        for z,b in zip(result[2],ref[2]):
                            runrows.append(dict(**meta,method=name,**z,delta=z['passed']-b['passed'],gap_loss=int(b['clean']>z['clean'])))
            for i,sec in enumerate(t):
                match={k:int(a[0][i]>=0) for k,a in marked.items()}
                m=match['M']
                reason=cause(sec,n,marked['D1'][0][i])
                evidence=strongest(sec,n['Dall'])
                offset=next((round((u-sec)*1000,3) for u in sorted(n['D1'][:,0],key=lambda v:abs(v-sec)) if abs(u-sec)<=.05+1e-9),None)
                points.append(dict(**meta,time=round(start+sec,6),band=band(prev[i]),stem=label(sec),reason=reason,
                    **match,raw_score=evidence,D1_nearest_ms=offset,M_miss='hit' if m else ('below' if match['Mall'] else 'no_candidate')))
            for method in ('J','Dn','D1','D2'):
                a,h,_=marked[method]
                for ix,(sec,conf) in enumerate(n[method]):
                    if method=='J' and sec in n['M'][:,0]:continue
                    hit=bool(h[ix])
                    pos=np.flatnonzero(a==ix)
                    outcome=('redundant' if marked['M'][0][pos[0]]>=0 else 'new') if hit else ('collision' if len(near(sec,t[:,None])) else 'off_chart')
                    examples.append(dict(**meta,method=method,time=start+sec,score=conf,outcome=outcome))
    return charts,points,runrows,examples,windows

