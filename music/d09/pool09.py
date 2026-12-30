"""Prediction-only D09. Read no reference or validation examples here."""
from pathlib import Path
import sys,random,time,os
import numpy as np
H9=Path(__file__).resolve().parent
sys.path.insert(0,str(H9.parent/'d04'))
from scope import R,M,D,sha,rel,lock,read,write,verify,rows,table,check
O=R/'outputs/D09';W=R/'work/D09';V=R/'outputs/D05'
A=R/'work/D03/models';B=R/'work/D05'
TARGETS=['safe','broken','lost']
NAMES='slot ta tb a margin b b_margin b_minus_a has_b b_pass b_shift d1 d2 d3 next next2 residual_ratio sum_gap diff_edges A_before A_prev A_left A_right A_after B_before B_prev B_left B_right B_after A_back40 A_front40 B_back40 B_front40'.split()

def aligned(f,b,tb):
    right=np.searchsorted(b[:,0],f)
    left=np.searchsorted(b[:,0],f-1)
    high=np.searchsorted(b[:,0],f+1,side='right')
    check(np.all(high-left<=1),'B spacing')
    strength=np.zeros(len(f));shift=np.zeros(len(f))
    mask=left<high
    strength[mask]=b[left[mask],1]
    shift[mask]=b[left[mask],0]-f[mask]
    return strength,mask,shift

def density(f,ref):
    return (np.searchsorted(ref,f)-np.searchsorted(ref,f-40),
            np.searchsorted(ref,f+40,'right')-np.searchsorted(ref,f,'right'))

def frames(p):
    f=np.rint(p[:,0]*100).astype(int)
    check(np.all(np.diff(f)>=4) and np.isfinite(p).all() and np.allclose(f/100,p[:,0],atol=1e-9,rtol=0),'frames')
    return f

def features(pa,pb,ta,tb,slot):
    orig=np.flatnonzero(pa[:,1]>=ta)
    f=frames(pa)[orig];a=pa[orig,1]
    bf=frames(pb);b,seen,shift=aligned(f,np.column_stack((bf,pb[:,1])),tb)
    diff=np.diff(f)
    idx=np.flatnonzero((diff[:-2]<=20)&(diff[1:-1]<=20)&(diff[2:]<=20)&
                  (abs(diff[:-2]-diff[1:-1])<=1)&(a[3:]<=ta+.15))+3
    if not len(idx):return np.empty((0,len(NAMES))),idx
    d1,d2,d3=diff[idx-3],diff[idx-2],diff[idx-1]
    front=np.r_[diff,999,999]
    def neigh(v):
        z=np.r_[v,-1.,-1.]
        return [z[idx+i] for i in [-3,-2,-1,1,2]]
    x=np.column_stack([*[np.full(len(idx),v) for v in [int(slot),ta,tb]],
          a[idx],a[idx]-ta,b[idx],b[idx]-tb,b[idx]-a[idx],seen[idx],b[idx]>=tb,shift[idx],
          d1,d2,d3,front[idx],front[idx+1],2*d3/(d1+d2),d3+front[idx],abs(d3-front[idx]),
          *neigh(a),*neigh(b),*density(f[idx],f),*density(f[idx],bf[pb[:,1]>=tb])])
    check(x.shape==(len(idx),len(NAMES)) and np.isfinite(x).all(),'shape')
    return x,orig[idx]

def partition(z):
    ids=sorted(z['infer']);random.Random(909).shuffle(ids)
    check(len(set(ids))==len(ids)==95 and not set(ids)&set(z['train']+z['cal']),'original fold')
    return {g:i%5 for i,g in enumerate(ids)}

def freeze():
    files={}
    for folder,names in [(D,['split.csv','features.json','locked-predictions.json']),(V,['plan.json','prediction-lock.json'])]:
        seal=read(folder/'seal.json')
        for n in names:
            p=rel(folder/n);files[p]=seal[p]
    verify(files)
    blocked={v[2:] for v in read(M.parent/'protocols/v7-split.json')['sealed']}
    ids={v['id']:v['group'] for v in rows(D/'split.csv') if v['partition']=='train' and v['format']=='DX'}
    check(len(set(ids.values()))==285 and all(i[2:] not in blocked for i in ids),'training')
    jobs=[v for v in read(V/'plan.json')['jobs'] if v['fold'] in [0,1,2]]
    check(len(jobs)==9,'jobs')
    for seed in [703,704,705]:
        groups=[g for v in jobs if v['seed']==seed for g in v['infer']]
        check(set(groups)==set(ids.values()) and len(groups)==285,'coverage')
    aa=read(D/'locked-predictions.json');bb=read(V/'prediction-lock.json')
    tasks=[]
    for z in jobs:
        name=z['name'];part=partition(z)
        check(z['leaves']==15 and z['size']==285 and set(z['train']+z['infer'])==set(ids.values()),'job')
        for f,l in [(A/(name+'.json'),aa),(B/(name+'.json'),bb),(B/(name+'.npz'),bb)]:
            files[rel(f)]=l[rel(f)]
        files[rel(A/(name+'.npz'))]=read(A/(name+'.json'))['sha']
        tasks.append(dict(name=name,seed=z['seed'],fold=z['fold'],inner=part))
    files.update(lock([Path(__file__),H9/'protocol.md',M/'d04/scope.py',M/'d05/measure.py',
                       M/'diag03/metrics.py',M/'groups.py',M/'d05/tables.py']))
    verify(files)
    write(O/'plan.json',dict(hashes=files,tasks=tasks,features=NAMES))
    for task,z in zip(tasks,jobs):
        name=task['name'];f=W/(name+'.npz');receipt=f.with_suffix('.json')
        ma=read(A/(name+'.json'));mb=read(B/(name+'.json'))
        check(z==ma['job']==mb['job'] and ma['threshold']==mb['base'],'threshold')
        ta=ma['threshold'];tb=mb['threshold']
        target={i for i,g in ids.items() if g in task['inner']}
        charts=[];xx=[];ii=[];total=0
        with np.load(A/(name+'.npz')) as pa,np.load(B/(name+'.npz')) as pb:
            check(set(pa.files)==target=={tag.split('_')[0] for tag in pb.files},'OOF files')
            for tag in sorted(pb.files):
                sid,k=tag.split('_');g=ids[sid]
                check(k in '456','DX')
                x,idx=features(pa[sid],pb[tag],ta,tb,k)
                charts.append(dict(job=name,seed=z['seed'],fold=z['fold'],inner=task['inner'][g],id=sid,group=g,slot=k,
                        first=total,n=len(idx),K=int(len(idx)>=2),ta=ta,tb=tb))
                xx.append(x);ii.append(idx);total+=len(idx)
        data=dict(x=np.vstack(xx),ids=np.concatenate(ii))
        if not f.exists():
            tmp=f.with_suffix('.pending.npz');np.savez(tmp,**data);tmp.rename(f)
        with np.load(f) as u:check(all(np.array_equal(u[k],v) for k,v in data.items()),'immutable pool')
        write(receipt,dict(charts=charts,sha=sha(f)))
        print(name,total,sum(c['K'] for c in charts))
    paths=[W/(t['name']+ext) for t in tasks for ext in ('.json','.npz')]
    write(O/'pool-lock.json',lock([O/'plan.json',*paths]))
def plan():
    verify(read(O/'pool-lock.json'))
    q=read(O/'plan.json');verify(q['hashes'])
    return q['tasks']
def pool(task):
    f=W/(task['name']+'.npz')
    with np.load(f) as u:return read(f.with_suffix('.json'))['charts'],u['x'],u['ids']
def span(c):return slice(c['first'],c['first']+c['n'])
if __name__=='__main__':freeze()
