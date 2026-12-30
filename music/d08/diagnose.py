"""Descriptive checks only. Never changes rankings or the registered decision."""
from study import *
from statistics import mean

def collect():
    verify(read(O/'prediction-lock.json'))
    t=O/'tables'
    raw=rows(t/'candidates.csv')
    numbers=['frame','hit_J','pick_R','pick_T','off','on','suppressed','on_only','K']
    for q in raw:
        for k in numbers:q[k]=int(q[k])
        for k in ['O','S','C','R','T']:q[k]=float(q[k])
    check(len(raw)==119,'rows')
    desc=[]
    for label,pool in [('all',raw)]+[(k,[q for q in raw if q['slot']==k]) for k in ['4','5','6']]:
        for condition,fn in [('pool',lambda q:True),('J_hit',lambda q:q['hit_J']),
                   ('J_miss',lambda q:not q['hit_J']),('T_only',lambda q:q['pick_T'] and not q['pick_R']),
                   ('R_only',lambda q:q['pick_R'] and not q['pick_T']),('both',lambda q:q['pick_R'] and q['pick_T']),
                   ('lost_time',lambda q:q['off'] and not q['on'])]:
            rr=[q for q in pool if fn(q)]
            if not rr:continue
            desc.append(dict(slot=label,condition=condition,n=len(rr),groups=len({q['group'] for q in rr}),
               exact=count(rr,0),near=count(rr,1),hits=sum(q['hit_J'] for q in rr),
               has_off=sum(q['off']>0 for q in rr),has_on=sum(q['on']>0 for q in rr),
               lost_time=sum(q['off']>0 and q['on']==0 for q in rr),
               removed_any=sum(q['suppressed']>0 for q in rr),
               removed=sum(q['suppressed'] for q in rr),added=sum(q['on_only'] for q in rr),
               **{'mean_'+k:mean(q[k] for q in rr) for k in ['O','C','S','R','T']}))
    paired=[]
    for keys,rr in by(raw,'group id slot seed'):
        if not rr[0]['K']:continue
        pos=[q for q in rr if q['hit_J']];neg=[q for q in rr if not q['hit_J']]
        if not pos or not neg:continue
        pairs=list(itertools.product(pos,neg))
        vals={k:mean((a[k]>b[k])+.5*(a[k]==b[k]) for a,b in pairs) for k in ['R','T']}
        paired.append(dict(zip(['group','id','slot','seed'],keys),n=len(rr),pos=len(pos),
                         neg=len(neg),pairs=len(pairs),**vals))
    res=[]
    for arm in ['R','T']:
        groups=[mean(x[arm] for x in rr) for _,rr in by(paired,'group')]
        res.append(dict(arm=arm,mixed_cells=len(paired),mixed_groups=len(groups),
                 pairs=sum(x['pairs'] for x in paired),within_group_order=mean(groups) if groups else None))
    return dict(descriptive=desc,order_cells=paired,order_summary=res)
if __name__=='__main__':
    out=O/'diagnostics';out.mkdir()
    for name,rr in collect().items():
        if rr:table(out/(name+'.csv'),rr)
