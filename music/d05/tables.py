from measure import *
from statistics import mean
from collections import Counter

MET='f1 point_ap precision recall run_ap coverage run_cover oracle_rate window_cover complete_rate strict_rate pass_rate gap_error fast_cover fast_pass shared_recall only_recall'.split()
COUNT='ref predictions hits fp covered lost runs cap oracle windows positive complete exact passed clean extras miss_candidate miss_selection inside after repairs breaks net gap_loss gap_recovery added dropped fast fast_cap fast_hits shared shared_hit only only_hit short'.split()
def by(rr,keys):
    keys=keys.split();index=defaultdict(list)
    for r in rr:index[tuple(r[k] for k in keys)].append(r)
    for t,x in index.items():yield dict(zip(keys,t)),x
def avg(zz):
    v=[x for x in zz if x is not None]
    return mean(v) if v else None
def total(rr,keys):return {k:sum(x[k] for x in rr) for k in keys}
def split(rr):
    yield 'all',rr
    for k,x in by(rr,'slot'):yield k['slot'],x

def macro(rr):
    result=total(rr,COUNT)
    result.update(charts=len(rr),groups=len(set(x['group'] for x in rr)))
    groups=[x for _,x in by(rr,'group')]
    for m in MET:
        v=[avg(r[m] for r in g) for g in groups]
        result[m]=avg(v);result[m+'_n']=sum(x!=None for x in v)
    return result

def compare(aa,bb):
    ix=lambda r:(r['group'],r['id'],r['slot'],r['seed'])
    a1={ix(r):r for r in aa}
    guard(len(a1)==len(aa)==len(bb),'paired')
    pairs=[]
    for b in bb:
        ar=a1[ix(b)]
        p={m:b[m]-ar[m] if b[m]!=None and ar[m]!=None else None for m in MET}
        pairs.append(dict(group=b['group'],seed=b['seed'],**p))
    groups=[]
    for g,rr in sorted(by(pairs,'group'),key=lambda pair:pair[0]['group']):
        seeds=[x for _,x in by(rr,'seed')]
        groups.append(dict(**g,**{m:avg(avg(u[m] for u in s) for s in seeds) for m in MET}))
    out=[]
    for m in MET:
        vals=np.asarray([x[m] for x in groups if x[m]!=None])
        if len(vals)==0:continue
        rng=np.random.default_rng(706)
        means=vals[rng.integers(len(vals),size=(5000,len(vals)))].mean(1)
        lo,hi=np.quantile(means,[.025,.975])
        out.append(dict(metric=m,delta=vals.mean(),lo=lo,hi=hi,n=len(vals),win=int((vals>1e-12).sum()),loss=int((vals< -1e-12).sum())))
    return out,groups

def collect():
    verify(read(O/'scored.json'));verify(read(O/'score-lock.json'))
    data=[];gaps=[];pairs=[];cost=[]
    for z in read(O/'plan.json')['jobs']:
        f=z['name']+'.json'
        r=read(S/f)
        data+=r['rows'];gaps+=r['gaps'];pairs+=r['pairs']
        b=read(V/f);old=read(a.RUN/f)
        cost.append(dict(job=z['name'],before=old['threshold'],after=b['threshold'],old_total=old['total_s'],
                 old_fit=old['fit_s'],**{k:b[k] for k in ('total_s','fit_s','free_min','peak_MiB','n','pos','training_sha')}))
    return data,gaps,pairs,cost
def main():
    data,gaps,pairs,cost=collect()
    per=[];overall=[];paired=[];songs=[];ci=[]
    for tag,rr in by(data,'part arm seed'):
        for slot,x in split(rr):
            per.append(dict(**tag,slot=slot,**macro(x)))
    for tag,rr in by(per,'part arm slot'):
        guard(len(rr)==3,'seed')
        overall.append(dict(**tag,**{k:avg(x[k] for x in rr) for k in rr[0] if k not in tag and k!='seed'}))
    for tag,rr in by(data,'part'):
        for slot,pool in split(rr):
            arms={a0['arm']:sub for a0,sub in by(pool,'arm')}
            for left,right in [('A','B'),('A','F'),('F','B'),('A','K'),('R','B')]:
                stats,gg=compare(arms[left],arms[right])
                name=right+'-'+left
                ci.extend(dict(**tag,slot=slot,contrast=name,**u) for u in stats)
                songs.extend(dict(**tag,slot=slot,contrast=name,**u) for u in gg)
    def collapse(values,keys,metrics):
        return [dict(**key,**total(sub,metrics.split())) for key,sub in by(values,keys)]
    rr=collapse(gaps,'part arm slot band seed','n passed extras complete repairs breaks gap_loss gap_recovery')
    pp=collapse(pairs,'part arm slot other seed','shared shared_hit only only_hit other_only fp_near_other')
    # Acceptance uses the B-A contrast on the same 61 validation groups only.
    valid={r['arm']:r for r in overall if r['part']=='valid' and r['slot']=='all'}
    primary=next(r for r in ci if r['contrast']=='B-A' and r['part']=='valid' and r['metric']=='pass_rate' and r['slot']=='all')
    old,new=valid['A'],valid['B']
    tests=dict(positive_net=new['net']>0,lower_positive=bool(primary['lo']>0),f1_nondecreasing=new['f1']>=old['f1'],
        extras_nonincreasing=new['extras']<=old['extras'],preserve_all=new['gap_loss']==0)
    print(tests,primary,flush=True)
    root=O/'tables';root.mkdir()
    for name,v in dict(by_chart=data,by_group=songs,by_seed=per,overall=overall,paired=ci,fast=rr,overlap=pp,
                       by_chart_gap=gaps,by_chart_overlap=pairs,resources=cost).items():
        table(root/(name+'.csv'),v)
    dump(O/'gate.json',dict(tests=tests,accepted=all(tests.values()),primary=primary))
if __name__=='__main__':main()
