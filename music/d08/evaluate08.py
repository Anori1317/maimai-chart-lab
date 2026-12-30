"""Score the fixed D08 prediction lock on the selected OOF rows only."""
from study import *
import numpy as np
from collections import Counter
from statistics import mean
sys.path.insert(0,str(M/'d05'))
import measure as m5
from measure import m,groups

ARMS=('A','J','R','T')
COUNTS='n K picked hits gained lost net_hit repairs breaks net_run extra gap_loss passed clean runs predictions references matched exposed inside gap'.split()

def evaluate_cell(events,t,peaks):
    q=events[0]
    meta={k:q[k] for k in ('id','group','slot','seed','fold','start')}
    base=peaks[peaks[:,1]>=q['ta'],0]
    check(all(peaks[u['index'],1]==u['score'] and abs(peaks[u['index'],0]*100-u['frame'])<1e-8 for u in events),'J peak')
    check(all(u['K']==len(events)//2 and u['ta']==q['ta'] for u in events),'cell')
    rs=np.asarray(list(groups.runs(t)),dtype=np.int64).reshape(-1,2)
    a0,h0=m.assign(t,base)
    f0=m5.flags(t,base,a0,rs)
    rows_out=[];runs_out=[]
    for arm in ARMS:
        chosen=[u for u in events if arm=='J' or (arm!='A' and u['pick_'+arm])]
        check(len(chosen)==dict(A=0,J=len(events),R=q['K'],T=q['K'])[arm],'K')
        times=np.array(sorted(u['frame'] for u in chosen))/100.
        p=np.sort(np.r_[base,times])
        check((np.diff(p)>=.04-1e-8).all(),'spacing')
        a,h=m.assign(t,p)
        f=m5.flags(t,p,a,rs)
        delta=f[:,0]-f0[:,0]
        gained=int(((a0<0)&(a>=0)).sum())
        lost=int(((a0>=0)&(a<0)).sum())
        hits=0
        for u in chosen:
            pos=np.searchsorted(p,u['frame']/100)
            check(p[pos]==u['frame']/100,'position')
            u['hit_'+arm]=int(h[pos])
            hits+=int(h[pos])
        check(h.sum()-h0.sum()==gained-lost,'one-to-one')
        inside=gap=exposed=0
        for n,(i,j) in enumerate(rs):
            body=(times>=t[i]-.025)&(times<=t[j]+.025)
            after=(times>t[j]+.025)&(times<t[j+1]-.025)
            check(after.sum()==f[n,2]-f0[n,2] and f[n,1]<=f0[n,1],'pause attribution')
            if not (body.any() or after.any() or (f[n]!=f0[n]).any()):continue
            inside+=int(body.any());gap+=int(after.any());exposed+=1
            runs_out.append(dict(**meta,arm=arm,first=t[i],last=t[j],following=t[j+1],length=j-i+1,
                delta=delta[n],gap_loss=f0[n,1]-f[n,1],extra=f[n,2]-f0[n,2],before=f0[n,0],now=f[n,0],
                body='|'.join(str(round(v*100)) for v in times[body]),pause='|'.join(str(round(v*100)) for v in times[after])))
        rows_out.append(dict(**meta,arm=arm,n=len(events),K=q['K'],picked=len(chosen),hits=hits,
               gained=gained,lost=lost,net_hit=gained-lost,repairs=int((delta==1).sum()),breaks=int((delta==-1).sum()),
               net_run=int(delta.sum()),extra=int((f[:,2]-f0[:,2]).sum()),gap_loss=int((f0[:,1]-f[:,1]).sum()),
               passed=int(f[:,0].sum()),clean=int(f[:,1].sum()),runs=len(rs),predictions=len(p),references=len(t),
               matched=int(h.sum()),inside=inside,gap=gap,exposed=exposed))
    mixed=int(0<sum(u['hit_J'] for u in events)<len(events))
    switches=sum(u['pick_R'] and not u['pick_T'] for u in events)
    for row in rows_out:row.update(mixed=mixed,switches=switches)
    return rows_out,runs_out

def paired(data):
    arr=np.array(data,float)
    rng=random.Random(809)
    draws=np.array([rng.choices(range(len(arr)),k=len(arr)) for _ in range(5000)])
    out=[]
    for i,name in enumerate(['net_hit_per_K','net_run','gap_loss','extra','breaks','repairs']):
        d=arr[:,i]
        lo,hi=np.percentile(d[draws].mean(axis=1),[2.5,97.5])
        out.append(dict(metric=name,n=len(arr),delta=d.mean(),lo=lo,hi=hi,
                        positive=int((d>0).sum()),negative=int((d<0).sum()),tied=int((d==0).sum())))
    return out

def summarize(cells):
    aggregate=[];diffs=[];songs=[]
    for slot in ['all','4','5','6']:
        sub=[r for r in cells if slot in ['all',r['slot']]]
        if not sub:continue
        pairs=[]
        for (group,),rr in by(sub,'group'):
            v={}
            for (arm,),aa in by(rr,'arm'):
                z=dict(slot=slot,group=group,arm=arm,**{k:sum(q[k] for q in aa) for k in COUNTS},
                       switches=sum(q['switches'] for q in aa),mixed=sum(q['mixed'] for q in aa),cells=len(aa))
                songs.append(z);v[arm]=z
            r,t=v['R'],v['T']
            check(t['picked']==r['picked']==t['K'],'song budget')
            if t['K']:
                pairs.append([(t['net_hit']-r['net_hit'])/t['K']]+[t[k]-r[k] for k in ('net_run','gap_loss','extra','breaks','repairs')])
        if pairs:diffs.extend(dict(slot=slot,**d) for d in paired(pairs))
        for (arm,),rr in by(sub,'arm'):
            ss=[v for v in songs if v['slot']==slot and v['arm']==arm]
            eligible=[v for v in ss if v['K']]
            rate=mean(z['net_hit']/z['K'] for z in eligible) if eligible and arm in ['R','T'] else None
            aggregate.append(dict(slot=slot,arm=arm,groups=len(ss),cells=len(rr),
                  budget_groups=len(eligible),budget_cells=sum(x['K']>0 for x in rr),
                  mixed_groups=sum(x['mixed']>0 for x in ss),mixed_cells=sum(x['mixed'] for x in rr),
                  changed_groups=sum(x['switches']>0 for x in ss),changed_cells=sum(x['switches']>0 for x in rr),
                  switches=sum(x['switches'] for x in rr),net_hit_per_K=rate,
                  **{k:sum(q[k] for q in rr) for k in COUNTS}))
    chosen={q['arm']:q for q in aggregate if q['slot']=='all'}
    r,t=chosen['R'],chosen['T']
    tests=dict(changed=t['changed_groups']>=12,lower=bool(diffs[0]['lo']>0),
               benefit=t['net_run']>0 and t['net_run']>=r['net_run'],
               breaks=t['breaks']==0,extras=t['extra']==0,clean=t['gap_loss']==0)
    return aggregate,diffs,songs,dict(expand=all(tests.values()),tests=tests,primary=diffs[0])

def evaluate():
    verify(read(O/'prediction-lock.json'));verify(read(O/'cached.json'))
    items=plan()
    events=read(W/'ranking.json')
    check({x['id'] for x in items}=={u['id'] for u in events} and len(events)==119,'selection')
    features=read(D/'features.json')
    cells=[];affected=[]
    for (sid,),rr in by(events,'id'):
        path=R/'work/D03'/(sid+'.json')
        check(sha(path)==features[sid],'label hash')
        labels=read(path)['labels']
        for (job,slot),sub in by(rr,'job slot'):
            t=np.asarray(labels[slot]['times'],float)
            with np.load(R/'work/D03/models'/(job+'.npz')) as a:
                v,w=evaluate_cell(sub,t,a[sid])
            cells.extend(v);affected.extend(w)
    ag,ci,songs,gate=summarize(cells)
    return dict(candidates=events,cells=cells,affected=affected,overall=ag,paired=ci,by_group=songs),gate
if __name__=='__main__':
    tables,gate=evaluate()
    root=O/'tables';root.mkdir()
    for name,rr in tables.items():table(root/(name+'.csv'),rr)
    write(O/'gate.json',gate)
    print(gate)
