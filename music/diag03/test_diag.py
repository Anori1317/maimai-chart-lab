from fit import *
from metrics import *
from sklearn.metrics import average_precision_score
def test():
    rng=np.random.default_rng(7)
    for _ in range(25):
        t=np.cumsum(rng.choice([.04,.0625,.125,.25],200))
        p=np.sort(rng.choice(np.arange(0,t[-1],.01),250,replace=False))
        v=np.round(rng.random(len(p)),1)
        rs=np.array(list(groups.runs(t)),dtype=int).reshape(-1,2)
        r=evaluate(t,rs,p,v,windows(p,v),.55,True)
        assert abs(r['point_ap']-average_precision_score(groups.assign(t,p)[1],v))<1e-10
        assert abs(hits(t,p,v,.55)-r['f1'])<1e-10
    t=np.array([0.,.5,.6,.7,1.]);p=t.copy();v=np.ones(len(p));rs=np.array([[1,3]])
    r=evaluate(t,rs,p,v,windows(p,v),.5,True)
    assert r['pass_rate']==r['run_ap']==1
    print('metrics OK')
def leak():
    j=jobs()
    valid={r['group'] for r in j['active'] if r['partition']=='valid'}
    assert len(valid)==61
    plan=list(schedule(j))
    for z in plan:
        a,c,b=map(lambda k:set(z[k]),('train','cal','infer'))
        assert not a&valid and c<=a and len(c)==16
        if z['fold']==3:assert b==a|valid
        else:assert not a&b and not b&valid
    for full in plan[3::4]:
        others=[set(x['infer']) for x in plan if x['fold']!=3 and all(x[k]==full[k] for k in ('seed','size','leaves'))]
        assert sum(map(len,others))==len(full['train']) and set.union(*others)==set(full['train'])
    print('split OK')
if __name__=='__main__':test();leak()
