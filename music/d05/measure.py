"""Evaluate only after every full and cross-fitted model is sealed."""
from experiment import *
import metrics as m
from base import groups,table,f1
import itertools
from numba import njit
S=O/'scored'
@njit
def flags(t,p,idx,rs):
    out=np.zeros((len(rs),5),np.int64)
    for k in range(len(rs)):
        i,j=rs[k]
        full=(idx[i:j+1]>=0).all()
        exact=full and idx[j]-idx[i]==j-i
        low=np.searchsorted(p,t[j]+.025,side='right')
        high=np.searchsorted(p,t[j+1]-.025,side='left')
        out[k,0]=exact and low>=high
        out[k,1]=low>=high
        out[k,2]=max(0,high-low)
        out[k,3]=full
        out[k,4]=exact
    return out
@njit
def upper(t,p,rs):
    ok=0
    for i,j in rs:
        k=np.searchsorted(p,t[i]-.025)
        for a0 in range(i,j+1):
            while k<len(p) and p[k]<t[a0]-.025:k+=1
            if k>=len(p) or p[k]>t[a0]+.025:break
            k+=1
        else:ok+=1
    return ok

def ranking(t,rs,peaks,th):
    p,v=peaks.T
    original=m.evaluate(t,rs,p,v,m.windows(p,v),th)
    cap=upper(t,p,rs)
    r={k:original[k] for k in 'peaks covered point_ap coverage cap run_cover windows positive run_ap window_cover fast_cover'.split()}
    r.update(oracle=cap,oracle_rate=m.ratio(cap,len(rs)))
    return r,m.assign(t,p)[0],original

def choose(p,k):
    return p[np.sort(np.argsort(-p[:,1],kind='stable')[:k]),0]

def selections(pa,pb,ta,tb):
    orig=pa[pa[:,1]>=ta,0];new=pb[pb[:,1]>=tb,0]
    return {'A':orig,'F':pb[pb[:,1]>=ta,0],'B':new,'K':choose(pb,len(orig)),'R':choose(pa,len(new))}

def sharing(labels,k):
    t=labels[k]
    sets={}
    for other,u in labels.items():
        if k==other:continue
        idx,h=m.assign(t,u)
        sets[other]=(idx>=0,u[~h])
    return sets
def marker(t,rs,p,reference,baseline,rank,targets):
    idx,h=m.assign(t,p)
    f=flags(t,p,idx,rs)
    a0,f0=baseline
    n,complete,exact,clean,w,cap,mc,ms,extras,fast,fc,fw=m.assess(t,rs,p,idx,reference)
    guard([w,clean,extras,complete,exact]==list(f.sum(0)) and cap==rank['cap'],'match')
    hit=int(h.sum());pred=len(p)
    j=rs[:,0];delta=np.round((t[j+1]-t[j])*1000,6)
    mask=delta<80
    guard(mask.sum()==fast,'fast')
    diff=f[:,0]-f0[:,0]
    gap=f[:,1]-f0[:,1]
    def total(b):return int(b.sum())
    r=dict(**rank,ref=len(t),predictions=pred,hits=hit,fp=pred-hit,lost=rank['covered']-hit,
        precision=m.ratio(hit,pred),recall=m.ratio(hit,len(t)),f1=f1(hit,pred,len(t)),
        runs=n,complete=complete,exact=exact,clean=clean,passed=w,miss_candidate=mc,miss_selection=ms,
        inside=complete-exact,after=exact-w,extras=extras,complete_rate=m.ratio(complete,n),
        strict_rate=m.ratio(exact,n),pass_rate=m.ratio(w,n),gap_error=m.ratio(n-clean,n),
        fast=fast,fast_pass=m.ratio(fw,fast),fast_hits=fw,fast_cap=fc,
        repairs=total(diff>0),breaks=total(diff<0),net=int(diff.sum()),
        gap_loss=total(gap<0),gap_recovery=total(gap>0),
        added=total((idx>=0)&(a0<0)),dropped=total((idx<0)&(a0>=0)))
    by_gap=[]
    bins=np.searchsorted([40,80,125],delta,side='right')
    for k,band in enumerate(['lt40','40_80','80_125','ge125']):
        use=bins==k
        by_gap.append(dict(band=band,n=total(use),passed=int(f[use,0].sum()),extras=int(f[use,2].sum()),
            complete=int(f[use,3].sum()),repairs=total(diff[use]>0),breaks=total(diff[use]<0),
            gap_loss=total(gap[use]<0),gap_recovery=total(gap[use]>0)))
    pair=[]
    for k,(same,other) in targets.items():
        cross=m.assign(other,p[~h])[1] if len(other) else np.zeros(0,bool)
        pair.append(dict(other=k,shared=total(same),shared_hit=total(same&(idx>=0)),only=total(~same),
           only_hit=total((~same)&(idx>=0)),other_only=len(other),fp_near_other=total(cross)))
    shared=np.logical_or.reduce([q[0] for q in targets.values()])
    r.update(shared=total(shared),shared_hit=total(shared&(idx>=0)),only=total(~shared),only_hit=total((~shared)&(idx>=0)),
        shared_recall=m.ratio(total(shared&(idx>=0)),total(shared)),only_recall=m.ratio(total((~shared)&(idx>=0)),total(~shared)))
    return r,by_gap,pair

def score(z,info):
    name=z['name'];br=read(V/(name+'.json'))
    guard(z==br['job'] and br['code']==digest(O/'plan.json'),'record')
    ta=br['base'];tb=br['threshold']
    truth=read(a.OUT/'scores'/(name+'.json'))['rows']
    baseline={(x['id'],x['slot']):x for x in truth}
    rows=[];gaps=[];pairs=[]
    with np.load(a.RUN/(name+'.npz')) as aa,np.load(V/(name+'.npz')) as bb:
        guard(set(bb.files)=={s+'_'+k for s in aa.files for k in info[s]['labels']},'preds')
        for s in aa.files:
            p=aa[s];g=info[s]['group']
            guard(g in z['infer'] and (g not in z['train'] or z['fold']==3),'partition')
            part=info[s]['partition'] if z['fold']==3 else 'oof'
            for k,t in info[s]['labels'].items():
                meta=dict(id=s,group=g,slot=k,fold=z['fold'],seed=z['seed'],part=part)
                rs=np.array(list(groups.runs(t)),dtype='i8').reshape(-1,2)
                q=bb[s+'_'+k]
                pa=ranking(t,rs,p,ta);pb=ranking(t,rs,q,tb)
                sets=selections(p,q,ta,tb)
                a0=m.assign(t,sets['A'])[0];base=(a0,flags(t,sets['A'],a0,rs))
                targets=sharing(info[s]['labels'],k)
                for arm,v in sets.items():
                    rank,reference,orig=pa if arm in ('A','R') else pb
                    val,brk,links=marker(t,rs,v,reference,base,rank,targets)
                    if arm in ('A','B'):
                        guard(all(orig[x]==y for x,y in val.items() if x in orig),'D03 implementation')
                    if arm=='A':
                        old=baseline[s,k]
                        guard(old['part']==part and all(old[x]==y for x,y in val.items() if x in old),'baseline mismatch '+s)
                    target=len(sets[{'K':'A','R':'B'}.get(arm,arm)])
                    tag=dict(**meta,arm=arm)
                    rows.append(dict(**tag,**val,short=target-len(v),threshold={'A':ta,'F':ta,'B':tb}.get(arm)))
                    gaps.extend(dict(**tag,**u) for u in brk)
                    pairs.extend(dict(**tag,**u) for u in links)
    guard(len(rows)==len(truth)*5,'row count')
    return dict(rows=rows,gaps=gaps,pairs=pairs)

def main():
    verify(read(O/'prediction-lock.json'))
    schedule,j,files=locked()
    guard(read(O/'plan.json')==dict(jobs=schedule,files=files),'plan mismatch')
    verify(read(a.OUT/'scored.json'))
    info=a.getdata(j)
    S.mkdir(exist_ok=True)
    dump(O/'score-lock.json',hashes([Path(__file__),O/'prediction-lock.json',a.OUT/'scored.json']))
    for z in schedule:
        f=S/(z['name']+'.json')
        if not f.exists():dump(f,score(z,info))
        print(z['name'],peak(),mem(),flush=True)
    dump(O/'scored.json',hashes([S/(z['name']+'.json') for z in schedule]))
if __name__=='__main__':main()
