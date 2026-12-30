from predict13 import *
from score11 import pair
from collections import defaultdict,Counter
def group(data,keys):
    result=defaultdict(list)
    for r in data:result[tuple(r[k] for k in keys.split())].append(r)
    return result
def err(values):
    return dict(mae=float(np.mean(np.abs(values))) if len(values) else None,
                median=float(np.median(values)) if len(values) else None)
def analyze(index,mode):
    cases=[];trace=[];frozen=[];removals=[]
    for (pool,i),rr in index.items():
        ref=read(W/f'ref{i}.json');truth=[e['ms'] for e in ref['events']]
        kinds=[e['kind'] for e in ref['events']]
        before=[q['ms'] for q in rr]
        after=[q['T'] for q in rr] if mode=='T' else [q['ms'] for q in rr if not q['drop']]
        check(len(truth)==32 and truth==sorted(set(truth)),'ground truth')
        check(after==sorted(set(after)),'distinct')
        if mode=='T':check(len(before)==len(after),'budget')
        base=pair(truth,before,25)
        if mode=='T':
            for j,k in base.items():
                frozen.append(dict(pool=pool,id=i,kind=kinds[j],ref=truth[j],src=rr[k]['src'],lead=rr[k]['lead'],
                     move=rr[k]['move'],A=before[k]-truth[j],T=after[k]-truth[j]))
        else:
            assigned={k:j for j,k in base.items()}
            for k,q in enumerate(rr):
                if not q['drop']:continue
                j=assigned.get(k)
                removals.append(dict(**q,kind=kinds[j] if j is not None else 'unmatched',
                    ref=truth[j] if j is not None else None,drum_support=int('D' in q['src']),
                    near_end=int(any(abs(v-q['ms'])<=50 for v in ref['ends']))))
        for tol in [10,25,50]:
            pre=pair(truth,before,tol);post=pair(truth,after,tol)
            for j,v in enumerate(truth):
                trace.append(dict(pool=pool,id=i,tol=tol,ref=v,kind=kinds[j],
                    A_ms=before[pre[j]] if j in pre else None,new_ms=after[post[j]] if j in post else None,
                    gain=int(j not in pre and j in post),loss=int(j in pre and j not in post)))
            for arm,pred,match in [('A',before,pre),(mode,after,post)]:
                extra=[t for k,t in enumerate(pred) if k not in match.values()]
                c=Counter(kinds[j] for j in match)
                cases.append(dict(pool=pool,id=i,arm=arm,tol=tol,ref=len(truth),n=len(pred),tp=len(match),
                    fp=len(extra),fn=len(truth)-len(match),lost=len(set(pre)-set(match)),gained=len(set(match)-set(pre)),
                    end_fp=sum(any(abs(v-ms)<=50 for v in ref['ends']) for ms in extra),
                    end_tp=sum(v for k,v in c.items() if k.startswith('end_')),
                    weak=c['bed_weak']+c['end_weak'],rapid=c['rapid'],complete=int(c['rapid']==6),
                    **err([pred[k]-truth[j] for j,k in match.items()])))
    return cases,trace,frozen,removals

def evaluate(mode,index):
    cases,trace,fr,removed=analyze(index,mode)
    summary=[];intervals=[];categories=[];fixed=[]
    for key,rr in group(cases,'pool tol arm').items():
        pool,tol,arm=key
        sums={k:sum(r[k] for r in rr) for k in 'ref n tp fp fn lost gained end_fp end_tp weak rapid complete'.split()}
        summary.append(dict(pool=pool,tol=tol,arm=arm,**sums,precision=sums['tp']/sums['n'],
                        recall=sums['tp']/sums['ref'],f1=2*sums['tp']/(sums['n']+sums['ref'])))
    for (pool,tol,kind),rr in group(trace,'pool tol kind').items():
        a=[r['A_ms']-r['ref'] for r in rr if r['A_ms'] is not None]
        b=[r['new_ms']-r['ref'] for r in rr if r['new_ms'] is not None]
        categories.append(dict(pool=pool,tol=tol,kind=kind,n=len(rr),A=len(a),new=len(b),lost=sum(r['loss'] for r in rr),
             gained=sum(r['gain'] for r in rr),**{'A_'+k:v for k,v in err(a).items()},**{'new_'+k:v for k,v in err(b).items()}))
    for (pool,tol),rr in group(cases,'pool tol').items():
        a=[z for z in rr if z['arm']=='A'];b=[z for z in rr if z['arm']==mode]
        check(len(a)==len(b)==8 and all(x['id']==y['id'] for x,y in zip(a,b)),'pair')
        for k in 'tp fp end_fp end_tp weak complete'.split():
            diff=np.asarray([t[k]-s[k] for s,t in zip(a,b)])
            draw=np.random.default_rng(1309 if mode=='T' else 1409).integers(8,size=(5000,8))
            lo,hi=np.quantile(diff[draw].mean(axis=1),[.025,.975])
            intervals.append(dict(pool=pool,tol=tol,metric=k,delta=diff.mean(),lo=lo,hi=hi,
                  up=int(sum(diff>0)),tie=int(sum(diff==0)),down=int(sum(diff<0))))
    if mode=='T':
        for (pool,),rr in group(fr,'pool').items():
            for arm in ['A','T']:
                vals=[z[arm] for z in rr]
                fixed.append(dict(pool=pool,arm=arm,n=len(vals),**err(vals),moved=sum(z['move'] for z in rr),
                          improved=sum(abs(z['T'])<abs(z['A']) for z in rr),worse=sum(abs(z['T'])>abs(z['A']) for z in rr)))
    tests={}
    for pool in ['PM','PMD']:
        a,b=[q for q in summary if q['pool']==pool and q['tol']==25]
        if mode=='T':
            fa,fb=[q for q in fixed if q['pool']==pool]
            lo=next(q['lo'] for q in intervals if q['pool']==pool and q['tol']==10 and q['metric']=='tp')
            tests[pool]=dict(lower=bool(lo>0),no_loss=b['lost']==0,mae=fb['mae']<fa['mae'],rapid=b['complete']>=a['complete'],
                        budget=a['n']==b['n'])
        else:
            fewer=next(q['down'] for q in intervals if q['pool']==pool and q['tol']==25 and q['metric']=='fp')
            tests[pool]=dict(half=fewer>=4,fewer=b['fp']<a['fp'],no_loss=b['lost']==0)
    eligible=all(tests['PM'].values()) and (mode=='T' or all(tests['PMD'].values()))
    return dict(cases=cases,trace=trace,summary=summary,paired=intervals,by_kind=categories,
                frozen=fr,fixed_summary=fixed,removed=removed),dict(eligible=eligible,tests=tests)
def locked():
    for name in ['plan','cache','prediction-lock']:verify(read(O/(name+'.json')))
    return group(read(W/'predictions.json'),'pool id')
if __name__=='__main__':
    index=locked()
    for mode,folder in [('T',O),('B',Z)]:
        tables,gate=evaluate(mode,index)
        root=folder/'tables';root.mkdir()
        for name,rows in tables.items():
            if rows:table(root/(name+'.csv'),rows)
        write(folder/'gate.json',gate)
        print(mode,gate)
