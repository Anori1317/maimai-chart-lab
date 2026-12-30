from rule11 import *
from collections import Counter
def pair(ref,pred,tol):
    """Monotone assignment, maximize matches then minimize total ms error."""
    n=len(ref);m=len(pred)
    dp=[[(0,0,()) for _ in range(m+1)] for _ in range(n+1)]
    for i in range(1,n+1):
        for j in range(1,m+1):
            options=[dp[i-1][j],dp[i][j-1]]
            diff=abs(ref[i-1]-pred[j-1])
            if diff<=tol:
                k,v,trace=dp[i-1][j-1]
                options.append((k+1,v-diff,trace+((i-1,j-1),)))
            dp[i][j]=max(options,key=lambda a:a[:2])
    return dict(dp[-1][-1][2])

def evaluate(i,tol):
    z=read(W/f'ref{i}.json');rr=read(W/f'pred{i}.json')
    ref=[e['ms'] for e in z['events']]
    kinds=[e['kind'] for e in z['events']]
    check(len(ref)==len(set(ref))==17 and ref==sorted(ref),'design')
    records=[];trace=[];changed=[]
    for arm in ['A','B']:
        pred=[r['ms'] for r in rr if arm=='A' or not r['drop']]
        hit=pair(ref,pred,tol)
        if arm=='A':
            first=set(hit)
            prior={pred[j]:kinds[k] for k,j in hit.items()}
        errors=[ms for j,ms in enumerate(pred) if j not in hit.values()]
        reasons=Counter(kinds[k] for k in hit)
        extra=sum(any(abs(e-ms)<=50 for e in z['ends']) for ms in errors)
        rec=dict(i=i,gap=z['gap'],fade=z['fade'],tol=tol,arm=arm,ref=len(ref),pred=len(pred),
             tp=len(hit),fp=len(errors),fn=len(ref)-len(hit),release_fp=extra,
             lost=len(first-set(hit)),gained=len(set(hit)-first),silence_fp=sum(ms>=11000 for ms in errors),
             complete=int(reasons['rapid']==6),**{k:reasons[k] for k in sorted(set(kinds))})
        records.append(rec)
        trace.extend(dict(i=i,tol=tol,arm=arm,kind=kinds[k],ref_ms=v,matched_ms=pred[hit[k]] if k in hit else None,
                       delta_ms=pred[hit[k]]-v if k in hit else None) for k,v in enumerate(ref))
        trace.extend(dict(i=i,tol=tol,arm=arm,kind='extra',matched_ms=v) for v in errors)
    for r in rr:
        if r['drop']:changed.append(dict(i=i,tol=tol,**r,previous_match=prior.get(r['ms'],''),
                 near_end=int(any(abs(e-r['ms'])<=50 for e in z['ends']))))
    return records,trace,changed

def summarize(data):
    result=[];pairs=[]
    for tol in [25,10,50]:
        arms=[]
        for arm in ['A','B']:
            sub=[v for v in data if v['tol']==tol and v['arm']==arm]
            sums={k:sum(v[k] for v in sub) for k in sub[0] if k not in ('i','gap','fade','arm','tol')}
            sums.update(tol=tol,arm=arm,precision=sums['tp']/sums['pred'],recall=sums['tp']/sums['ref'],
                        f1=2*sums['tp']/(sums['pred']+sums['ref']))
            result.append(sums);arms.append(sub)
        for k in ['tp','fp','release_fp','complete','end_noise','end_new','end_same','rapid']:
            v=np.array([b[k]-a[k] for a,b in zip(*arms)])
            rng=np.random.default_rng(1109)
            low,hi=np.percentile(v[rng.integers(8,size=(5000,8))].mean(axis=1),[2.5,97.5])
            pairs.append(dict(tol=tol,metric=k,delta=float(v.mean()),lo=low,hi=hi,
                              increase=int(sum(v>0)),decrease=int(sum(v<0)),tie=int(sum(v==0))))
    a,b=result[:2]
    tests=dict(half=next(q['decrease'] for q in pairs if q['tol']==25 and q['metric']=='release_fp')>=4,
               fewer=b['fp']<a['fp'],no_tp_lost=b['lost']==0,
               end_attacks=all(b[k]>=a[k] for k in ['end_noise','end_new','end_same']),rapid=b['complete']>=a['complete'])
    return result,pairs,dict(eligible=all(tests.values()),tests=tests)
def run():
    verify(read(O/'prediction-lock.json'));verify(read(O/'plan.json'));verify(read(O/'cache.json'))
    rec=[];trace=[];changed=[]
    for tol in [25,10,50]:
        for i in range(8):
            rr,tt,cc=evaluate(i,tol);rec+=rr;trace+=tt;changed+=cc
    out,pairs,gate=summarize(rec)
    return dict(cases=rec,trace=trace,filtered=changed,summary=out,paired=pairs),gate
if __name__=='__main__':
    vv,gate=run()
    root=O/'tables';root.mkdir()
    for k,z in vv.items():
        if z:table(root/(k+'.csv'),z)
    write(O/'gate.json',gate)
    print(gate,vv['summary'][:2])
