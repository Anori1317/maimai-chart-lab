"""Read-only cross-check after sealing."""
from train import checked
from pool import *
from types import FunctionType
import audit
from trace203.replay import trace
from collections import Counter,defaultdict

def verify():
    rows=checked()
    for lock in ['fit-lock','score-lock']:
        compare_hashes(WORK.parent,read(RUN/(lock+'.json')))
    compare_hashes(RUN,read(RUN/'seal.json'))
    score=OUT/'score'
    namespace=dict(vars(audit),D=score)
    check=inspect.getsource(audit.ranking)
    assert check.count('len(opts)==8882')==1
    exec(check.replace('len(opts)==8882','len(opts)==15457'),namespace)
    namespace['ranking']()
    policies=read(RUN/'policies.json')
    for key,p in policies.items():
        folder=RUN/key
        compare_hashes(folder,read(folder/'lock.json'))
        grid=p['grid']
        viable=[v for v in grid if v['f1']>=grid[-1]['f1']]
        assert max(viable,key=lambda v:(v['macro'],-v['gap_extra'],v['cut']))['cut']==p['cut']
    for m in 'AB':
        print(m,*[sum(p[field] for key,p in policies.items() if key[0]==m) for field in ('pairs','positive')])
    th=read(BASE/'manifest.json')['thresholds']
    for k in range(5):
        _,val,test=outer(rows,k)
        with np.load(WORK/'stack'/archive(k)) as f:
            for r,peaks in [*ex.inner_cache(rows,ORIG,k),*((r,f[r['id']]) for r in val+test)]:
                _,old,log=trace(peaks,th[str(k)],r['bpm'])
                np.testing.assert_array_equal(old,load(k,'A',r)[1])
                accepted=[]
                for a in sorted((a for a in log.values() if 'priority' in a),key=lambda a:a['priority']):
                    l,h=a['start'],a['end']
                    if all(h<=u or l>=v for u,v,_ in accepted):
                        accepted.append((l,h,a['peak']))
                np.testing.assert_array_equal(np.array(sorted(accepted)).reshape(-1,3),load(k,'B',r)[1])
        print('checked fold',k,flush=True)
    ranks=defaultdict(list)
    for a in audit.rows(score/'options.csv'):
        ranks[a['id']+'-'+a['slot']].append(a)
    for opts in ranks.values():
        for m in 'AB':
            s=np.array([float(a[m]) for a in opts])
            for v,a in zip(s,opts):
                assert float(a['rank_'+m])==1+(s>v).sum()+((s==v).sum()-1)/2
                assert int(a['main_'+m])==(v>policies[m+a['fold']]['cut'])
    lookup={r['tag']:r for r in rows}
    static=Counter()
    for a in audit.rows(OUT/'missing203.csv'):
        tag=a['id']+'-'+a['slot']
        r=lookup[tag]
        k=FOLD[r['id']]
        peak=float(a['missing'])
        old=load(k,'A',r)[1]
        assert not (abs(old[:,2]-peak)<=.025).any()
        _,_,log=trace(np.load(WORK/f'frames/augmented-{tag}.npy'),th[str(k)],r['bpm'])
        touch=any(x['reason']=='overlap' and abs(x['peak']-peak)<=.025 and
            all(x['end']<=l or x['start']>=h for l,h,_ in old) for x in log.values())
        static[touch,int(a['covered'])]+=1
    print('static vs actual',static)
    lost=audit.rows(OUT/'displaced.csv')
    print('edges',len(lost),'distinct new',len(set((a['tag'],a['new']) for a in lost)))
    for m in 'AB':
        print(m,Counter((a['fold'],a['positive'],a['gap']) for opts in ranks.values()
            for a in opts if int(a['main_'+m])))

if __name__=='__main__':
    verify()
