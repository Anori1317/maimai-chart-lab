from propose import *
import measure as m5
import tables as t5
from base import groups
from collections import defaultdict
from statistics import mean
import metrics as m

def score(part):
    pack=read(W6/(part+'.json'))
    ev=defaultdict(list)
    for x in pack['events']:ev[x['job'],x['id'],x['slot']].append(x)
    data=[];changed=[];detail=[];bands=[]
    for head,charts in t5.by(pack['charts'],'job'):
        job=head['job']
        old=read(m5.S/(job+'.json'))
        baseline={(x['id'],x['slot']):x for x in old['rows'] if x['arm']=='A' and x['part']==part}
        with np.load(a.RUN/(job+'.npz')) as aa:
            for z in charts:
                s,k=z['id'],z['slot']
                peaks=aa[s]
                guard(z['group']==baseline[s,k]['group'],'group mismatch')
                path=a.W/(s+'.json')
                guard(digest(path)==FEATURES[s],'label hash')
                labels={u:np.array(o['times']) for u,o in read(path)['labels'].items()}
                t=labels[k];rs=np.array(list(groups.runs(t)),dtype=int).reshape(-1,2)
                targets=m5.sharing(labels,k)
                items=ev[job,s,k]
                keep=sealed_arm(peaks,z['ta'],items)
                p=peaks[keep['A'],0]
                a0=m.assign(t,p)[0];f0=m5.flags(t,p,a0,rs)
                ix,y=m.assign(t,peaks[:,0])
                # Fixed ranks are rechecked on all A peaks. Nothing is refitted.
                rank,ref,orig=m5.ranking(t,rs,peaks,z['ta'])
                for arm,sel in keep.items():
                    meta={u:z[u] for u in ['id','group','part','seed','fold','slot']}
                    meta['arm']=arm
                    v=peaks[sel,0]
                    val,gaps,_=m5.marker(t,rs,v,ref,(a0,f0),rank,targets)
                    decision=peaks[:,1].copy()
                    decision[sel]+=2;decision[keep['A']]+=2
                    val.update(priority_ap=m.finite(m.ap(decision,y)),short=0,inserts=len(sel)-len(p))
                    if arm=='A':
                        guard(all(baseline[s,k][u]==w for u,w in val.items() if u in baseline[s,k]),'A mismatch')
                        guard(abs(val['priority_ap']-rank['point_ap'])<1e-12,'score order')
                    data.append(dict(**meta,**val))
                    bands.extend(dict(**meta,**b) for b in gaps)
                    if len(v)==len(p):continue
                    idx,h=m.assign(t,v);f=m5.flags(t,v,idx,rs)
                    added=[x for x in items if x['reason']=='accept' or (arm=='U' and x['reason']=='no_B')]
                    guard(len(added)==val['inserts'],'addition ledger')
                    times=np.array([x['frame'] for x in added])/100
                    for q,sec in zip(added,times):
                        loc=np.searchsorted(v,sec)
                        guard(v[loc]==sec,'time')
                        assigned=np.flatnonzero(idx==loc)
                        detail.append(dict(**meta,**{u:q[u] for u in ('prev','left','frame','right','next','score','reason')},
                            bframe=q.get('bframe'),bscore=q.get('bscore'),matched=int(h[loc]),
                            reference=t[assigned[0]] if len(assigned) else None,
                            new_reference=int(len(assigned)>0 and a0[assigned[0]]<0)))
                    for n in np.flatnonzero((f!=f0).any(1)):
                        i,j=rs[n]
                        lo,hi=t[j]+.025,t[j+1]-.025
                        in_gap=(times>lo)&(times<hi)
                        near=(times>=t[i]-.025)&(times<=t[j]+.025)
                        repair=int(f[n,0]-f0[n,0]);gap=int(f0[n,1]-f[n,1])
                        guard(gap>=0 and int(f[n,2]-f0[n,2])==in_gap.sum(),'gap attribution')
                        changed.append(dict(**meta,first=t[i],last=t[j],following=t[j+1],length=j-i+1,
                            delta=repair,gap_loss=gap,extra_before=f0[n,2],extra_after=f[n,2],
                            full_before=f0[n,3],full_after=f[n,3],exact_before=f0[n,4],exact_after=f[n,4],
                            inside_frames='|'.join(str(o['frame']) for o,b in zip(added,near) if b),
                            gap_frames='|'.join(str(o['frame']) for o,b in zip(added,in_gap) if b),
                            anchors='|'.join(str((o['prev'],o['left'],o['frame'],o['right'],o['next'])) for o,b in zip(added,near|in_gap) if b)))
    return data,changed,detail,bands

def summarize(data):
    per=[];overall=[];ci=[];songs=[]
    for key,rr in t5.by(data,'part seed arm'):
        for slot,sub in t5.split(rr):
            stats=t5.macro(sub)
            stats['priority_ap']=mean(mean(x['priority_ap'] for x in g) for _,g in t5.by(sub,'group'))
            per.append(dict(**key,slot=slot,inserts=sum(x['inserts'] for x in sub),**stats))
    for key,rr in t5.by(per,'part arm slot'):
        guard(len(rr)==3,'seeds')
        overall.append(dict(**key,**{k:t5.avg(x[k] for x in rr) for k in rr[0] if k not in key and k!='seed'}))
    for key,rr in t5.by(data,'part'):
        for slot,pool in t5.split(rr):
            arms={k['arm']:v for k,v in t5.by(pool,'arm')}
            for l,r in [('A','J'),('A','U'),('U','J')]:
                tag=dict(**key,slot=slot,contrast=r+'-'+l)
                # Same D05 routine, restrict CI to registered outcomes. Original AP included.
                orig=t5.MET
                try:
                    t5.MET='pass_rate f1 point_ap run_ap priority_ap complete_rate gap_error fast_pass'.split()
                    pairs,gg=t5.compare(arms[l],arms[r])
                finally:t5.MET=orig
                ci.extend(dict(**tag,**q) for q in pairs)
                songs.extend(dict(**tag,**q) for q in gg)
    primary=next(z for z in ci if z['slot']=='all' and z['part']=='valid' and z['contrast']=='J-A' and z['metric']=='pass_rate')
    val={x['arm']:x for x in overall if x['slot']=='all' and x['part']=='valid'}
    u,v=val['A'],val['J']
    tests=dict(positive_net=v['net']>0,positive_lower=bool(primary['lo']>0),f1=v['f1']>=u['f1'],extras=v['extras']<=u['extras'],clean=v['gap_loss']==0)
    return per,overall,ci,songs,dict(accepted=all(tests.values()),tests=tests,primary=primary)

def run():
    global FEATURES
    start=time.perf_counter()
    inputs()
    for f in ['prediction-lock','oof-lock','valid-lock']:verify(read(O6/(f+'.json')))
    verify(read(O6/'plan.json')['files'])
    verify(read(d.O/'scored.json'))
    FEATURES=read(a.OUT/'features.json')
    data=[];changed=[];detail=[];bands=[];audit=[];events=[]
    for part in ['oof','valid']:
        for arr,partdata in zip([data,changed,detail,bands],score(part)):arr.extend(partdata)
        blind=read(W6/(part+'.json'))
        audit+=blind['charts'];events+=blind['events']
    per,overall,ci,songs,gate=summarize(data)
    print(len(data),len(changed),len(detail),gate,flush=True)
    root=O6/'tables';root.mkdir()
    fails=[q for q in changed if q['delta']<0 or q['gap_loss'] or q['extra_after']>q['extra_before']]
    for name,rr in dict(by_chart=data,by_seed=per,overall=overall,paired=ci,by_group=songs,changes=changed,
                       damage=fails,additions=detail,gaps=bands,gates=audit,events=events).items():
        table(root/(name+'.csv'),rr)
    dump(O6/'gate.json',gate)
    print(round(time.perf_counter()-start,2),d.peak())
if __name__=='__main__':run()
