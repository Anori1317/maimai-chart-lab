from train import checked
from pool import *
import reporting as rep
from collections import Counter,defaultdict
from types import FunctionType

def score():
    rows=checked()
    compare_hashes(WORK.parent,read(RUN/'fit-lock.json'))
    compare_hashes(RUN,read(RUN/'seal.json'))
    policies=read(RUN/'policies.json')
    assert set(policies)=={m+str(k) for m in 'AB' for k in range(5)}
    scores,validation={},[]
    for key,p in policies.items():
        folder=RUN/key
        compare_hashes(folder,read(folder/'lock.json'))
        assert p==read(folder/'policy.json')
        k=p['test']
        assert p['validation']==(k+1)%5 and set(p['training'])==set(range(5))-{k,(k+1)%5}
        for v in p['grid']:
            validation.append(dict(model=key[0],test=k,val=p['validation'],selected=int(v['cut']==p['cut']),
                added=v['added_total']-p['grid'][-1]['added_total'],**v))
        with np.load(folder/'scores.npz') as f:
            for r in outer(rows,k)[2]:
                tag=r['tag']
                scores.setdefault(tag,{})[key[0]]=f[tag]
    counts,groups=defaultdict(Counter),[]
    options=[]
    for r in rows:
        k=FOLD[r['id']]
        b,w,_=load(k,'B',r)
        t,s=r['times'],w[:,2]
        pred=scores[r['tag']]
        add=[s[pred[m]>policies[m+str(k)]['cut']] for m in 'AB']
        rep.record(r,b,[[],*add],counts,groups)
        best=set(gap.oracle(t,b,s)[0])
        rank={m:rep.prior.ranks(pred[m]) for m in 'AB'}
        for j,z in enumerate(ex.impact(t,b,s)):
            item=dict(id=r['id'],slot=r['slot'],fold=k,sec=s[j],positive=z['positive'],
                fixed=z['fixed'],broken=z['broken'],net=int(z['fixed']>z['broken']),
                optimal=int(s[j] in best),gap=int(z['gap_added']>0),clean=int(z['dirty']>0))
            for m in 'AB':
                item[m]=pred[m][j]
                item['rank_'+m]=rank[m][j]
                item['main_'+m]=int(pred[m][j]>policies[m+str(k)]['cut'])
            options.append(item)
    assert len(options)==15457 and sum(v['positive'] for v in options)==2146
    dest=OUT/'score'
    folder=dest/'main'
    folder.mkdir(parents=True)
    compare=FunctionType(rep.compare.__code__,dict(vars(rep),DEST=dest))
    compare(rows,{'main':policies},options,scores)
    save(folder/'validation.csv',validation)
    rep.summarize_grid(folder,counts,groups,policies,options)
    dump(RUN/'score-lock.json',fingerprints(WORK.parent,[HERE/'evaluate.py',RUN/'seal.json',
         *[p for p in dest.rglob('*') if p.is_file()]]))
    print(read(folder/'acceptance.json'))

if __name__=='__main__':
    score()
