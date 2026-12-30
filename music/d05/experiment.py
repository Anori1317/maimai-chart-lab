"""D05: one ordinal column. The original D03 fit, caches and output are read only."""
import sys
from pathlib import Path
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H.parent/'diag03'))
import fit as a
from fit import (np,time,os,threading,gc,sklearn,find_peaks,threadpool_limits,defaultdict,
    ROOT,read,rows,dump,digest,guard,rel,hashes,verify,mem,peak,reserve,fs,hashlib)
O=ROOT/'outputs/D05'
V=ROOT/'work/D05'

def locked():
    guard(__debug__,'validation required')
    for name in ['seal','fit-lock-v2','locked-predictions']:
        verify(read(a.OUT/(name+'.json')))
    j=a.jobs()
    schedule=[z for z in a.schedule(j) if z['size']==285 and z['leaves']==15]
    guard(len(schedule)==12 and schedule==read(a.OUT/'schedule.json')[12:16]+read(a.OUT/'schedule.json')[28:32]+read(a.OUT/'schedule.json')[44:48],'schedule')
    valid={r['group'] for r in j['active'] if r['partition']=='valid'}
    train={r['group'] for r in j['active'] if r['partition']=='train'}
    guard(len(train)==285 and len(valid)==61 and not train&valid,'split')
    blocked={x[2:] for x in read(a.M.parent/'protocols/v7-split.json')['sealed']}
    guard(all(x['id'][2:] not in blocked and x['format']=='DX' for x in j['active']),'scope')
    files=[H/'protocol.md',Path(__file__),a.OUT/'seal.json',a.OUT/'fit-lock-v2.json',a.OUT/'locked-predictions.json']
    for z in schedule:
        u=set(z['train']);p=set(z['infer'])
        guard(u<=train and z['cal']==z['train'][:16] and
              ((u==train and p==train|valid) if z['fold']==3 else (not p&u and p|u==train)),'isolation')
        f=a.RUN/(z['name']+'.json')
        log=read(f)
        guard(log['job']==z and log['sklearn']==sklearn.__version__ and log['sha']==digest(f.with_suffix('.npz')),'A lock')
        files.append(f)
    return schedule,j,hashes(files)

def samples(info,seed):
    # The arrays returned by D03, not a resampled variant, go into the fitter.
    raw=a.sample_train(info,seed)
    labels=defaultdict(list)
    for sid,r in info.items():
        if r['partition']=='train':
            for k,t in r['labels'].items():labels[r['group']].append((sid,k,t))
    for g,batch in raw.items():
        for (s,ix,y),(sid,k,t) in zip(batch,labels[g],strict=True):
            lab,mask=fs.training_mask(t,info[sid]['n'],sid)
            use=np.flatnonzero(mask)
            rng=np.random.default_rng([seed,int(sid),int(k)])
            expected=np.sort(rng.choice(use,min(len(use),320),replace=False))
            guard(s==sid and np.array_equal(expected,ix) and np.array_equal(lab[ix],y),'sample drift')
    return raw,labels

def assemble(data,z):
    raw,labels=data
    x,y=a.matrix(raw,z['train'])
    v=np.empty(len(y),dtype='f')
    start=0
    h=hashlib.sha256()
    for g in z['train']:
        for (s,ix,_),(sid,k,_) in zip(raw[g],labels[g],strict=True):
            h.update((g+'-'+sid+'-'+k).encode());h.update(ix.tobytes())
            v[start:start+len(ix)]=int(k)
            start+=len(ix)
    guard(start==len(y) and set(v)=={4,5,6},'slots')
    h.update(memoryview(x));h.update(memoryview(y))
    return x,y,v,h.hexdigest()

def train(X,y):
    return a.HistGradientBoostingClassifier(max_iter=40,max_leaf_nodes=15,min_samples_leaf=65,
            learning_rate=.095,l2_regularization=2,early_stopping=False,random_state=47).fit(X,y)

def parity(z,info,data):
    f=O/'baseline-check.json'
    if f.exists():return
    reserve(1.12)
    start=time.perf_counter()
    x,y,v,key=assemble(data,z)
    clf=train(x,y)
    ids=[s for s,r in info.items() if r['group'] in z['infer']+z['cal']]
    pred=a.infer(clf,ids,info)
    th,curve=a.calibrate(info,pred,z['cal'])
    log=read(a.RUN/(z['name']+'.json'))
    guard(th==log['threshold'] and curve==log['curve'],'A threshold')
    with np.load(a.RUN/(z['name']+'.npz')) as old:
        guard(set(old.files)=={s for s in ids if info[s]['group'] in z['infer']} and all(np.array_equal(old[s],pred[s]) for s in old.files),'A peaks')
        check=dict(name=z['name'],equal_peaks=len(old.files),threshold=th,training_sha=key,
            rows=len(y),elapsed=time.perf_counter()-start,peak=peak())
    dump(f,check);print('baseline',check,flush=True)

def predict(clf,z,info):
    meta={};out={}
    use=set(z['infer']+z['cal'])
    for s,r in info.items():
        if r['group'] not in use:continue
        for k,t in r['labels'].items():
            meta[s+'_'+k]=dict(id=s,slot=k,group=r['group'],labels={k:t})
    tags=list(meta)
    for i in range(0,len(tags),4):
        chunk=tags[i:i+4]
        n=sum(info[meta[k]['id']]['n'] for k in chunk)
        x=np.empty((n,113),dtype='f')
        j=0
        for k in chunk:
            s=meta[k]['id'];end=j+info[s]['n']
            x[j:end,:112]=np.load(a.W/(s+'.npy'),mmap_mode='r')
            x[j:end,-1]=int(meta[k]['slot']);j=end
        p=clf.predict_proba(x)[:,1];del x
        j=0
        for k in chunk:
            end=j+info[meta[k]['id']]['n']
            v=p[j:end];ix=find_peaks(np.r_[-1,v,-1],distance=4)[0]-1
            out[k]=np.c_[ix/100,v[ix]]
            j=end
    th,curve=a.calibrate(meta,out,z['cal'])
    return th,curve,{k:v for k,v in out.items() if meta[k]['group'] in z['infer']}

def fit(z,info,data):
    path=V/(z['name']+'.npz');f=path.with_suffix('.json')
    code=digest(O/'plan.json')
    if f.exists():
        r=read(f)
        guard(r['code']==code and r['job']==z and r['sha']==digest(path),'B lock')
        return
    reserve(1.12)
    free=[mem()];stop=threading.Event()
    def monitor():
        while not stop.wait(.15):
            free.append(mem())
            if free[-1]<3.18:os._exit(77)
    threading.Thread(target=monitor,daemon=True).start()
    start=time.perf_counter()
    x,y,v,key=assemble(data,z)
    prev=read(a.RUN/f.name)
    guard(len(y)==prev['n'] and int(y.sum())==prev['pos'],'count')
    if z['name']=='15-703-285-0':guard(key==read(O/'baseline-check.json')['training_sha'],'fit mismatch')
    X=np.column_stack([x,v])
    guard(np.array_equal(X[:,:112],x) and np.array_equal(X[:,112],v),'input')
    del x
    clf=train(X,y);del X
    mid=time.perf_counter()
    th,curve,pred=predict(clf,z,info)
    tmp=path.with_suffix('.tmp.npz')
    np.savez(tmp,**pred)
    if path.exists():
        with np.load(path) as old:guard(all(np.array_equal(old[k],v) for k,v in pred.items()),'orphan')
    else:tmp.rename(path)
    stop.set()
    rec=dict(job=z,code=code,training_sha=key,n=len(y),pos=int(y.sum()),base=prev['threshold'],threshold=th,
        curve=curve,sha=digest(path),fit_s=mid-start,total_s=time.perf_counter()-start,free_min=min(free),peak_MiB=peak())
    dump(f,rec);print(z['name'],rec['base'],th,round(rec['total_s'],2),min(free),peak(),flush=True)

def main(smoke):
    schedule,j,files=locked()
    dump(O/'plan.json',dict(jobs=schedule,files=files))
    info=a.getdata(j);last=None
    with threadpool_limits(limits=5,user_api='openmp'):
        for z in schedule:
            if last!=z['seed']:
                data=samples(info,z['seed']);last=z['seed']
            if z==schedule[0]:parity(z,info,data)
            fit(z,info,data)
            if smoke:return
            gc.collect()
    dump(O/'prediction-lock.json',hashes([O/'plan.json',O/'baseline-check.json']+[V/(z['name']+ext) for z in schedule for ext in ['.json','.npz']]))
if __name__=='__main__':main('--smoke' in sys.argv)
