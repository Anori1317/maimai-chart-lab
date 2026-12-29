"""Read-only validation replay. Outer folds see the selected cut only."""
from study import *
import csv

def records(name):
    with (OUT4/name).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def audit(rows):
    for name in ['score','seal']:
        compare_hashes(WORK.parent,read(LOCK/(name+'.json')))
    policies=read(LOCK/'policies.json')
    folds={(r['method'],int(r['key'])):r for r in records('main/fold.csv') if r['band']=='all'}
    for key,p in policies.items():
        k=int(key[1])
        _,val,test=outer(rows,k)
        with np.load(JOB/key/'scores.npz') as f:
            s=sorted(float(a) for r in val for a in f[r['tag']])
            grid=p['grid']
            assert [v['bp'] for v in grid]==BP
            safe=[]
            for v in grid:
                n=len(s)*v['bp']//10000
                cut=s[-n-1] if v['bp'] and s else 1.01
                assert v['cut']==cut and s.count(cut)==v['ties']
                counts=defaultdict(Counter)
                for r in val:
                    b,w,_=load(k,'B',r)
                    add=w[f[r['tag']]>cut,2]
                    rep.record(r,b,[[],add,[]],counts,[])
                songs=[z for (sid,m,band),z in counts.items() if m=='A' and band=='all']
                rates=[Fraction(z['passed'],z['groups']) for z in songs if z['groups']]
                macro=sum(rates)/len(rates)
                a=sum(songs,Counter())
                assert macro==Fraction(v['macro']) and v['added']==a['added']
                assert v['gap_added']==a['gap_added'] and v['dirty_new']==a['dirty_new']
                assert v['f1']==2*a['hits']/(a['ref']+a['pred'])
                if v['f1']>=grid[-1]['f1'] and not a['dirty_new'] and not a['gap_added']:
                    safe.append((macro,-a['added'],cut))
            assert max(safe)[2]==p['cut']
            count=Counter()
            for r in test:
                b,w,_=load(k,'B',r)
                t=r['times']
                add=[sec for sec,prob in zip(w[:,2],f[r['tag']],strict=True) if prob>p['cut']]
                pred=np.sort(np.r_[b,add])
                ix,h=assign(t,pred)
                count.update(added=len(add),hits=int(sum(h)))
                for old,new in zip(group_scores(t,b,assign(t,b)[0]),group_scores(t,pred,ix),strict=True):
                    count.update(fixed=int(new[2]>old[2]),broken=int(new[2]<old[2]),
                                 gap_added=new[3]-old[3],dirty_new=int(old[3]==0<new[3]))
            assert all(int(folds[key[0],k][q])==v for q,v in count.items())
    for a in records('main/all.csv'):
        if a['band']!='all':
            continue
        m=a['method']
        song=[r for r in records('main/song.csv') if r['band']=='all' and r['method']==m and int(r['groups'])]
        d=[int(r['net'])/int(r['groups']) for r in song]
        ci=np.percentile(np.random.default_rng(704).choice(d,(5000,len(d))).mean(axis=1),[2.5,97.5])
        np.testing.assert_allclose(ci,[float(a['low']),float(a['high'])],atol=1e-12)
    print('80 validation rows, 10 fixed outer cuts and paired intervals OK')

if __name__=='__main__':
    audit(sealed()[0])
