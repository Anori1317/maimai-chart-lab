"""D06: no chart labels or audio are needed to propose additions."""
import sys,time
from pathlib import Path
H6=Path(__file__).resolve().parent
sys.path.insert(0,str(H6.parent/'d05'))
import experiment as d
from experiment import ROOT,a,read,rows,digest
from experiment import hashes,verify,dump,np,guard,rel
from base import table
from collections import Counter
O6=ROOT/'outputs/D06';W6=ROOT/'work/D06'
GATES=['edge','span','sides','inconsistent','not_double','no_A','off_mid','low_A','no_B','accept']
def inputs():
    verify(read(d.O/'seal.json'))
    verify(read(d.O/'prediction-lock.json'))
    schedule,_,files=d.locked()
    guard(read(d.O/'plan.json')==dict(jobs=schedule,files=files),'D05 lock')
    allow={r['id']:r for r in rows(a.OUT/'split.csv') if r['format']=='DX' and r['partition'] in ['train','valid']}
    return schedule,allow

def frames(p):
    ix=np.rint(p[:,0]*100).astype(int)
    guard(np.isfinite(p).all() and np.allclose(p[:,0],ix/100,atol=1e-9,rtol=0) and np.all(np.diff(ix)>=4),'peak geometry')
    return ix
def propose(pa,pb,ta,tb):
    ia=frames(pa);ib=frames(pb)
    anchors=np.flatnonzero(pa[:,1]>=ta)
    steps=np.diff(ia[anchors])
    validb=np.flatnonzero(pb[:,1]>=tb)
    bp=ib[validb]
    counts=dict.fromkeys(GATES,0)
    events=[]
    for j,gap in enumerate(steps):
        if j==0 or j+1==len(steps):counts['edge']+=1;continue
        if not 10<=gap<=24:counts['span']+=1;continue
        l,r=steps[j-1],steps[j+1]
        if not (5<=l<=12 and 5<=r<=12):counts['sides']+=1;continue
        if abs(l-r)>1:counts['inconsistent']+=1;continue
        if abs(gap-l-r)>2:counts['not_double']+=1;continue
        a0,a1,a2,a3=map(int,ia[anchors[j-1:j+3]])
        item=dict(prev=a0,left=a1,right=a2,next=a3)
        events.append(item)
        pool=list(range(anchors[j]+1,anchors[j+1]))
        if not pool:why='no_A'
        else:
            mid=[k for k in pool if abs(2*ia[k]-a1-a2)<=2 and min(ia[k]-a1,a2-ia[k])>=4]
            if not mid:why='off_mid'
            else:
                k=min(mid,key=lambda k:(-pa[k,1],abs(2*ia[k]-a1-a2),ia[k]))
                t=int(ia[k]);item.update(index=int(k),frame=t,score=float(pa[k,1]))
                if pa[k,1]<ta-.15:why='low_A'
                else:
                    z=validb[np.searchsorted(bp,t-1):np.searchsorted(bp,t+1,side='right')]
                    if not len(z):why='no_B'
                    else:
                        h=min(z,key=lambda i:(-pb[i,1],abs(ib[i]-t),ib[i]))
                        item.update(bframe=int(ib[h]),bscore=float(pb[h,1]))
                        why='accept'
        item.update(reason=why);counts[why]+=1
    guard(sum(counts.values())==len(steps),'counts')
    return counts,events

def sealed_arm(pa,ta,events):
    base=np.flatnonzero(pa[:,1]>=ta)
    keep={'A':base}
    for arm,whys in [('U',('accept','no_B')),('J',('accept',))]:
        add=[e['index'] for e in events if e['reason'] in whys]
        final=np.sort(np.r_[base,np.array(add,dtype=int)])
        guard(np.all(np.diff(final)>0) and np.all(np.diff(pa[final,0])>=.04-1e-8),'overlap')
        keep[arm]=final
    guard(np.all(np.isin(keep['J'],keep['U'])),'nested')
    return keep

def stage(part):
    start=time.perf_counter()
    schedule,allow=inputs()
    files=hashes([Path(__file__),H6/'protocol.md',d.O/'seal.json',d.O/'prediction-lock.json',a.OUT/'seal.json',a.OUT/'split.csv'])
    dump(O6/'plan.json',dict(files=files,jobs=schedule))
    if part=='valid':verify(read(O6/'oof-lock.json'))
    guard(part in ('valid','oof'),'stage')
    targets={s:r for s,r in allow.items() if r['partition']==('train' if part=='oof' else 'valid')}
    audit=[];events=[];seen=set()
    for z in schedule:
        if (z['fold']==3)!=(part=='valid'):continue
        name=z['name']
        rec=read(d.V/(name+'.json'))
        ta,tb=rec['base'],rec['threshold']
        guard(rec['job']==z and ta==read(a.RUN/(name+'.json'))['threshold'],'calibration')
        with np.load(a.RUN/(name+'.npz')) as aa,np.load(d.V/(name+'.npz')) as bb:
            for tag in bb.files:
                s,k=tag.split('_')
                if s not in targets:continue
                g=targets[s]['group']
                guard(g in z['infer'] and g not in z['train'] and g not in z['cal'] and (z['seed'],tag) not in seen,'leak')
                seen.add((z['seed'],tag))
                pa=aa[s]
                counts,ev=propose(pa,bb[tag],ta,tb)
                keep=sealed_arm(pa,ta,ev)
                meta=dict(job=name,id=s,group=g,slot=k,fold=z['fold'],seed=z['seed'],part=part,ta=ta,tb=tb)
                audit.append(dict(**meta,anchors=len(keep['A']),**counts))
                events.extend(dict(**meta,**x) for x in ev)
    guard(len(audit)==3*(588 if part=='oof' else 126),'coverage')
    dest=W6/(part+'.json')
    dump(dest,dict(charts=audit,events=events))
    dump(O6/(part+'-lock.json'),hashes([dest,O6/'plan.json']))
    if part=='valid':
        dump(O6/'prediction-lock.json',hashes([O6/f for f in ['oof-lock.json','valid-lock.json','plan.json']]))
    print(part,len(audit),len(events),{k:sum(x[k] for x in audit) for k in GATES},'seconds',round(time.perf_counter()-start,2))
if __name__=='__main__':stage(sys.argv[1])
