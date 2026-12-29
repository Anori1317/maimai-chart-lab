from run import *
import reporting as rep
from collections import Counter,defaultdict
import csv

def sealed():
    rows=prepare()
    compare_hashes(WORK.parent,read(JOB/'lock.json'))
    compare_hashes(WORK.parent,read(JOB/'seal.json'))
    policies=read(JOB/'policies.json')
    assert len(policies)==10
    for key,p in policies.items():
        d=JOB/key
        compare_hashes(d,read(d/'lock.json'))
        assert p==read(d/'policy.json')
    return rows,policies

def metrics(options):
    results=[]
    dist=[]
    stats={}
    for label in ('net','positive'):
        pair=[]
        for sid in ['pool',*sorted(FOLD)]:
            opts=[x for x in options if sid=='pool' or x['id']==sid]
            y=np.array([v[label] for v in opts],bool)
            row=dict(target=label,id=sid,n=len(opts),pos=int(y.sum()))
            for m in 'AB':
                s=np.array([v[m] for v in opts])
                row[m]=rep.prior.pr(y,s)[0] if y.any() else ''
                if sid=='pool':
                    for flag in (0,1):
                        a=s[y==flag]
                        q=np.quantile(a,[.1,.5,.9,.99])
                        dist.append(dict(target=label,model=m,flag=flag,n=len(a),mean=float(a.mean()),
                            p10=q[0],median=q[1],p90=q[2],p99=q[3],maximum=float(a.max()),above50=int(sum(a>.5))))
            results.append(row)
            if sid=='pool':
                pooled=[row[m] for m in 'AB']
            elif y.any():
                pair.append([row[m] for m in 'AB'])
        a,b=np.array(pair).T
        delta=b-a
        idx=np.random.default_rng(704).integers(0,len(delta),(5000,len(delta)))
        lo,hi=np.quantile(delta[idx].mean(1),[.025,.975])
        stats[label]=dict(songs=len(delta),A=float(a.mean()),B=float(b.mean()),pooled=pooled,
            delta=float(delta.mean()),low=float(lo),high=float(hi),won=int(sum(delta>0)),
            tied=int(sum(delta==0)),lost=int(sum(delta<0)))
    save(DEST/'ap.csv',results)
    save(DEST/'scale.csv',dist)
    dump(DEST/'metrics.json',stats)
    print(stats,flush=True)

def evaluate():
    rows,policies=sealed()
    scores={}
    validation=[]
    for key,p in policies.items():
        k=p['test']
        with np.load(JOB/key/'scores.npz') as f:
            for r in outer(rows,k)[2]:
                scores.setdefault(r['tag'],{})[key[0]]=f[r['tag']]
        for g in p['grid']:
            validation.append(dict(model=key[0],test=k,val=p['validation'],selected=int(g['cut']==p['cut']),**g))
    save(DEST/'validation.csv',validation)
    options=[]
    parts=[]
    for r in rows:
        sid,tag=r['id'],r['tag']
        k=FOLD[sid]
        b,w,_=load(k,'B',r)
        s=w[:,2]
        assert len(s)>=10
        pred=scores[tag]
        ranks={m:np.argsort(np.lexsort((s,-pred[m])))+1 for m in 'AB'}
        items=[]
        for j,z in enumerate(ex.impact(r['times'],b,s)):
            item=dict(id=sid,slot=r['slot'],fold=k,sec=s[j],positive=z['positive'],net=int(z['fixed']>z['broken']))
            for m in 'AB':
                item[m]=pred[m][j]
                item['rank_'+m]=int(ranks[m][j])
                item['main_'+m]=int(pred[m][j]>policies[m+str(k)]['cut'])
                for limit in (1,5,10):
                    item[f'top{limit}_'+m]=int(ranks[m][j]<=limit)
            items.append(item)
        parts.append((r,b,s,items))
        options.extend(items)
    assert len(options)==15457
    # Read prior external labels only after all predictions are sealed and rederived.
    compare_hashes(WORK.parent,read(RUN/'score-lock.json'))
    with (OUT/'score/options.csv').open(encoding='utf-8-sig') as f:
        for a,v in zip(csv.DictReader(f),options,strict=True):
            assert all(a[key]==str(v[key]) for key in ('id','slot','fold','sec','positive','net'))
            assert float(a['B'])==v['A']
    save(DEST/'options.csv',options)
    metrics(options)
    summary=[]
    for mode in ('main','top1','top5','top10'):
        counts,groups=defaultdict(Counter),[]
        for r,b,s,items in parts:
            add=[s[[bool(v[mode+'_'+m]) for v in items]] for m in 'AB']
            if mode!='main':
                assert len(add[0])==len(add[1])==int(mode[3:])
            rep.record(r,b,[[],*add],counts,groups)
        if mode=='main':
            folder=DEST/mode
            folder.mkdir()
            rep.summarize_grid(folder,counts,groups,policies,options)
        else:
            save(DEST/(mode+'-groups.csv'),groups)
        for m in rep.METHODS:
            total=Counter()
            for sid in sorted(FOLD):
                total.update(counts[sid,m,'all'])
            v=rep.summarize('all',m,'all',total)
            selected=[] if m=='M3' else [q for q in options if q[mode+'_'+m]]
            assert len(selected)==v['added']
            summary.append(dict(mode=mode,net_items=sum(a['net'] for a in selected),
                                point_items=sum(a['positive'] for a in selected),**v))
    save(DEST/'results.csv',summary)
    dump(JOB/'score-lock.json',fingerprints(WORK.parent,[SRC/'score.py',JOB/'seal.json',
         *[p for p in DEST.rglob('*') if p.is_file()]]))
    print(read(DEST/'main/acceptance.json'))

if __name__=='__main__':
    evaluate()
