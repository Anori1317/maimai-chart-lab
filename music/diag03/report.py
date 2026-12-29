from base import *
import itertools
S=OUT/'scores'
MET='point_ap coverage precision recall f1 run_ap run_cover oracle_rate window_cover complete_rate strict_rate pass_rate gap_error fast_cover fast_pass f50 pass50 gap50'.split()
TOT='ref peaks covered predictions hits fp lost runs cap oracle windows positive complete exact clean passed miss_candidate miss_selection inside after extras fast'.split()

def cluster(data,key):
    out=defaultdict(list)
    for r in data:out[key(r)].append(r)
    return out

def mean(values):
    v=[x for x in values if x is not None]
    return sum(v)/len(v) if v else None

def macro(rr):
    # Multiple charts per group, then equal groups. No substitution for undefined AP.
    return {g:{k:mean(x[k] for x in subset) for k in MET} for g,subset in cluster(rr,lambda r:r['group']).items()}

def summary(rr):
    gg=macro(rr)
    o=dict(groups=len(gg),charts=len(rr),**{k:sum(x[k] for x in rr) for k in TOT})
    for k in MET:
        valid=[x[k] for x in gg.values() if x[k]!=None]
        o[k]=mean(valid);o[k+'_n']=len(valid)
    return o
def subsets(rr):
    yield 'all',rr
    yield from sorted(cluster(rr,lambda r:r['slot']).items())

def compare(A,B,tag,output):
    # Paired charts first, then shared songs within seed, then mean over seeds per song.
    def indexed(rr):
        return {(x['seed'],x['group'],x['id'],x['slot']):x for x in rr}
    a,b=indexed(A),indexed(B)
    shared=sorted(a.keys() & b.keys())
    rng=np.random.default_rng(706)
    for slot in ('all','4','5','6'):
        keys=[k for k in shared if slot=='all' or k[-1]==slot]
        for metric in ['point_ap','f1','run_ap','pass_rate','complete_rate','gap_error','coverage','oracle_rate','window_cover']:
            dd=defaultdict(lambda:defaultdict(list))
            for k in keys:
                x,y=a[k][metric],b[k][metric]
                if x!=None and y!=None:dd[k[1]][k[0]].append(y-x)
            v=np.array([mean(mean(z) for z in song.values()) for song in dd.values()])
            if not len(v):continue
            diff=np.mean(v)
            lo,hi=np.quantile(v[rng.integers(len(v),size=(5000,len(v)))].mean(1),[.025,.975])
            output.append(dict(compare=tag,slot=slot,metric=metric,groups=len(v),delta=diff,lo=lo,hi=hi,
               wins=int((v>1e-12).sum()),losses=int((v< -1e-12).sum())))
def stratum(x,key):
    if key=='speed':return ['<120','120-149','150-179','180-199','200+'][int(np.searchsorted([120,150,180,200],x['bpm'],side='right'))]
    if key=='density':return ['<2','2-<4','4-<6','6+'][int(np.searchsorted([2,4,6],x['density'],side='right'))]
    if key=='level':return str(int(float(x['level'])))
    return x[key] or '未署名'

def write_report():
    verify(read(OUT/'scored.json'));verify(read(OUT/'score-lock.json'))
    schedule=read(OUT/'schedule.json')
    guard(len(read(OUT/'scored.json'))==73,'score lock')
    rows_all=[];resources=[]
    for z in schedule:
        k=z['name']
        m=read(W/'models'/(k+'.json'))
        resources.append(dict(name=k,**{a:m[a] for a in ('threshold','n','pos','fit_s','total_s','peak_MiB','free_min')}))
        data=read(S/(k+'.json'))['rows']
        for r in data:
            guard(r['runs']==r['miss_candidate']+r['miss_selection']+r['inside']+r['after']+r['passed'],'failure decomposition')
            guard(r['ref']==r['hits']+r['lost']+r['ref']-r['covered'],'point decomposition')
        rows_all.extend(data)
    by=cluster(rows_all,lambda x:(x['leaves'],x['size'],x['part']))
    per=[];strata=[];overall=[];pairs=[]
    for (leaves,size,part),pool in by.items():
        for seed,sub in cluster(pool,lambda x:x['seed']).items():
            assert len(set((r['id'],r['slot']) for r in sub))==len(sub)
            assert len(set(x['group'] for x in sub))==(61 if part=='valid' else size)
            for slot,rr in subsets(sub):
                per.append(dict(leaves=leaves,size=size,part=part,slot=slot,seed=seed,**summary(rr)))
        if leaves==15 and size==285:
            for slot,rr in subsets(pool):
                for name in ['genre','speed','density','level','designer','version']:
                    for v,sub in cluster(rr,lambda x:stratum(x,name)).items():
                        data=summary(sub)
                        strata.append(dict(part=part,slot=slot,field=name,bucket=v,**data))
    for key,entries in cluster(per,lambda x:(x['leaves'],x['size'],x['part'],x['slot'])).items():
        guard(len(entries)==3,'seeds')
        info={k:mean(x[k] for x in entries) for k in entries[0] if k not in ('leaves','size','part','slot','seed')}
        overall.append(dict(zip(['leaves','size','part','slot'],key),**info))
    for part in ['train','oof','valid']:
        for u,v in [(7,15),(15,31)]:compare(by[u,285,part],by[v,285,part],f'{part}_{v}-{u}leaf',pairs)
    for k in (71,214):compare(by[15,k,'valid'],by[15,285,'valid'],f'valid_285-{k}',pairs)
    for part in ('oof','train'):compare(by[15,285,part],by[15,285,'train' if part=='oof' else 'oof'],part+'_paired_gap',pairs)
    flux=[]
    for part,pool in cluster(read(S/'flux.json')['rows'],lambda x:x['part']).items():
        for slot,rr in subsets(pool):flux.append(dict(part=part,slot=slot,**summary(rr)))
    conflicts=[]
    for (part,pair),rr in cluster(read(OUT/'conflicts.json'),lambda x:(x['part'],x['pair'])).items():
        q=cluster(rr,lambda x:x['group'])
        conflicts.append(dict(part=part,pair=pair,groups=len(q),charts=len(rr),
            dice=mean(mean(y['dice'] for y in v) for v in q.values()),**{k:sum(y[k] for y in rr) for k in ['n1','n2','shared','only_lower','only_upper']}))
    # Seed-specific denominator details are kept in per. Aggregate counts below average across seeds.
    out=OUT/'tables'
    out.mkdir()
    for name,rr in [('by_seed',per),('learning',overall),('strata',strata),('paired',pairs),('conflict',conflicts),
                    ('flux',flux),('cost',resources),('per_chart',rows_all)]:
        table(out/(name+'.csv'),rr)
    print(len(rows_all),len(pairs),len(strata),flush=True)
if __name__=='__main__':write_report()
