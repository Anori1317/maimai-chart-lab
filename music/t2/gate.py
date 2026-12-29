from pool import *
import csv
from collections import Counter

def gate():
    rows=verified()
    items,losses,groups=[],[],[]
    data={}
    for r in rows:
        k,t,tag=FOLD[r['id']],r['times'],r['tag']
        b,wa,_=load(k,'A',r)
        wb=load(k,'B',r)[1]
        a,c=[set(map(tuple,w)) for w in (wa,wb)]
        base=group_scores(t,b,assign(t,b)[0])
        points=sorted(a|c,key=lambda x:x[2])
        impact={}
        for (l,h,s),z in zip(points,ex.impact(t,b,[v[2] for v in points]),strict=True):
            kind='common' if (l,h,s) in a&c else 'gain' if (l,h,s) in c else 'loss'
            dirty=[i for i,j,_,g in base if not g and t[j]+.025<s<t[j+1]-.025]
            assert len(dirty)==z['dirty']
            impact[s]=z
            items.append(dict(tag=tag,k=k,kind=kind,start=l,end=h,sec=s,dirty_ids='|'.join(map(str,dirty)),
                              **{key:z[key] for key in ['positive','fixed','broken','dirty','gap_added']}))
            if kind=='loss':
                for u,v,q in sorted(c-a):
                    if max(l,u)<min(h,v):
                        losses.append(dict(tag=tag,old=s,start=l,end=h,new=q,new_start=u,new_end=v))
        best={}
        for m,w in zip('AB',(wa,wb)):
            add,reachable=gap.oracle(t,b,w[:,2])
            pred=merge(b,add)
            best[m]={i:ok for i,j,ok,_ in group_scores(t,pred,assign(t,pred)[0])}
            if m=='A':
                with np.load(ORIG/(tag+'-oracle.npz')) as f:
                    np.testing.assert_array_equal(add,f['add'])
            else:
                data[tag]=(t,w[:,2],impact,reachable,best[m])
        groups.extend(dict(tag=tag,k=k,start=t[i],end=t[j],base=int(ok),old=int(best['A'][i]),
                           new=int(best['B'][i])) for i,j,ok,_ in base)
    for name,table in [('changes',items),('displaced',losses),('oracle',groups)]:
        save(OUT/(name+'.csv'),table)
    summary={}
    for part,kinds in [('old',['common','loss']),('new',['common','gain']),('gain',['gain']),('loss',['loss'])]:
        q=[a for a in items if a['kind'] in kinds]
        pos=sum(a['positive'] for a in q)
        summary[part]=dict(n=len(q),positive=pos,negative=len(q)-pos,dirty_items=sum(a['dirty']>0 for a in q),
            dirty_groups=len({(a['tag'],i) for a in q for i in a['dirty_ids'].split('|') if i}))
    full={s:sum(a[s] for a in groups) for s in ['base','old','new']}
    full.update(gain=sum(a['new']>a['old'] for a in groups),loss=sum(a['new']<a['old'] for a in groups))
    assert len(groups)==2422 and full['base']==323 and summary['old']['positive']==1341
    assert summary['old']['dirty_items']==355 and len({(a['tag'],a['old']) for a in losses})==184
    summary['oracle']=full
    summary['proceed']=bool(full['new']>full['old'] and summary['new']['positive']>1341)
    prior=ex.DEST/'verified'
    file=prior/'missing203.csv'
    assert digest(file)==read(prior/'hashes.json')[file.name]
    missing=[]
    with file.open(encoding='utf-8-sig') as f:
        for a in csv.DictReader(f):
            t,s,imp,reach,chosen=data[a['id']+'-'+a['slot']]
            i,j=np.searchsorted(t,[float(a['start']),float(a['end'])])
            match=s[abs(s-float(a['missing']))<=.025]
            missing.append(dict(**a,options='|'.join(map(str,match)),covered=int(len(match)>0),
               positive=int(any(imp[x]['positive'] for x in match)),reachable=int(j in reach),passed=int(chosen[i])))
    assert len(missing)==203
    save(OUT/'missing203.csv',missing)
    summary['missing']={s:sum(a[s] for a in missing) for s in ['covered','positive','reachable','passed']}
    print(summary,flush=True)
    dump(OUT/'gate.json',summary)
    dump(RUN/'gate-lock.json',fingerprints(WORK.parent,[HERE/'gate.py',RUN/'pool.json',file,*OUT.glob('*.*')]))

if __name__=='__main__':
    gate()
