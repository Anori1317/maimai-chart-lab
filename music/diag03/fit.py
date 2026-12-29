from prepare import *
from sklearn.ensemble import HistGradientBoostingClassifier
from scipy.signal import find_peaks
from threadpoolctl import threadpool_limits
from numba import njit
import sklearn,threading
RUN=W/'models'
SEEDS=(703,704,705)
GRID=np.arange(6,17)/20.
@njit
def hits(t,p,score,th):
    j=0;h=0;n=0
    for i in range(len(p)):
        if score[i]<th:continue
        n+=1
        while j<len(t) and p[i]>t[j]+.025:j+=1
        if j<len(t) and p[i]>=t[j]-.025 and p[i]<=t[j]+.025:
            h+=1;j+=1
    return 2*h/(n+len(t))

def schedule(j):
    valid=sorted(set(r['group'] for r in j['active'] if r['partition']=='valid'))
    for leaves in (15,7,31):
        for seed in SEEDS:
            for size in ((71,143,214,285) if leaves==15 else (285,)):
                active=j['order'][str(seed)][:size]
                for k in [0,1,2,3]:
                    tr=[s for i,s in enumerate(active) if i%3!=k]
                    te=active+valid if k==3 else active[k::3]
                    yield dict(name=f'{leaves}-{seed}-{size}-{k}',leaves=leaves,seed=seed,size=size,fold=k,
                               train=tr,cal=tr[:16],infer=te)
def getdata(j):
    ready=read(OUT/'features.json')
    info={}
    for r in j['active']:
        s=r['id'];meta=W/(s+'.json');x=W/(s+'.npy')
        guard(digest(meta)==ready[s],'receipt')
        d=read(meta);guard(digest(x)==d['sha'],'matrix')
        info[s]=dict(**r,n=d['n'],labels={k:np.array(a['times']) for k,a in d['labels'].items()})
    return info
def sample_train(info,seed):
    samples=defaultdict(list)
    for s,r in info.items():
        if r['partition']!='train':continue
        for slot,t in r['labels'].items():
            y,m=fs.training_mask(t,r['n'],s)
            indices=np.flatnonzero(m)
            rng=np.random.default_rng([seed,int(s),int(slot)])
            ix=np.sort(rng.choice(indices,min(320,len(indices)),replace=False))
            samples[r['group']].append((s,ix,y[ix]))
    return samples
def matrix(samples,tr):
    n=sum(len(y) for g in tr for s,ix,y in samples[g])
    X=np.empty((n,112),dtype='f');Y=np.empty(n,dtype=bool);i=0
    for g in tr:
        for s,ix,y in samples[g]:
            X[i:i+len(y)]=np.load(W/(s+'.npy'),mmap_mode='r')[ix]
            Y[i:i+len(y)]=y;i+=len(y)
    return X,Y
def infer(clf,ids,info):
    outputs={}
    # One contiguous inference call per four songs to bound working memory.
    for off in range(0,len(ids),4):
        chunk=ids[off:off+4]
        x=np.concatenate([np.load(W/(s+'.npy'),mmap_mode='r') for s in chunk])
        prob=clf.predict_proba(x)[:,1]
        a=0
        for s in chunk:
            b=a+info[s]['n']
            p=prob[a:b]
            ix=find_peaks(np.r_[-1,p,-1],distance=4)[0]-1
            outputs[s]=np.c_[ix/100,p[ix]]
            a=b
        del x
    return outputs
def calibrate(info,pred,cal):
    grades=defaultdict(list)
    for s,v in pred.items():
        g=info[s]['group']
        if g not in cal:continue
        for t in info[s]['labels'].values():
            grades[g].append([hits(t,v[:,0],v[:,1],th) for th in GRID])
    guard(set(grades)==set(cal),'calibration')
    curve=np.mean([np.mean(l,axis=0) for l in grades.values()],axis=0)
    return float(GRID[np.flatnonzero(curve==max(curve))[-1]]),curve.tolist()
def one(info,z,samples,lock):
    name=z['name']; log=RUN/(name+'.json');dst=RUN/(name+'.npz')
    if log.exists():
        r=read(log);guard(r['lock']==lock and digest(dst)==r['sha'] and r['job']==z,'model checkpoint');return
    reserve(1.12)
    free=[mem()];stop=threading.Event()
    def monitor():
        while not stop.wait(.25):free.append(mem())
    threading.Thread(target=monitor,daemon=True).start()
    t0=time.perf_counter()
    X,y=matrix(samples,z['train'])
    clf=HistGradientBoostingClassifier(max_iter=40,max_leaf_nodes=z['leaves'],min_samples_leaf=65,
        learning_rate=.095,l2_regularization=2,early_stopping=False,random_state=47)
    clf.fit(X,y);del X
    t1=time.perf_counter()
    use=set(z['infer']+z['cal'])
    ids=[s for s,r in info.items() if r['group'] in use]
    pred=infer(clf,ids,info)
    th,curve=calibrate(info,pred,z['cal'])
    result={s:q for s,q in pred.items() if info[s]['group'] in z['infer']}
    tmp=dst.with_suffix('.tmp.npz')
    np.savez(tmp,**result)
    if dst.exists():
        with np.load(dst) as old:guard(all(np.array_equal(old[k],v) for k,v in result.items()),'orphan')
    else:tmp.rename(dst)
    stop.set()
    rec=dict(job=z,lock=lock,sha=digest(dst),threshold=th,curve=curve,n=len(y),pos=int(y.sum()),
             fit_s=t1-t0,total_s=time.perf_counter()-t0,free_min=min(free),peak_MiB=peak(),sklearn=sklearn.__version__)
    dump(log,rec)
    print(name,th,round(rec['total_s'],2),min(free),peak(),flush=True)
    guard(min(free)>3,'reserve')
def main(smoke):
    j=jobs()
    schedule_list=list(schedule(j))
    RUN.mkdir(exist_ok=True)
    dump(OUT/'schedule.json',schedule_list)
    lock=hashes([Path(__file__),OUT/'schedule.json',OUT/'features.json',OUT/'freeze.json'])
    dump(OUT/'fit-lock-v2.json',lock)
    info=getdata(j)
    guard(len(info)==347 and len(schedule_list)==72,'schedule')
    previous=None
    with threadpool_limits(limits=5,user_api='openmp'):
        for z in schedule_list:
            if previous!=z['seed']:samples=sample_train(info,z['seed']);previous=z['seed']
            one(info,z,samples,lock)
            if smoke:return
            gc.collect()
    dump(OUT/'locked-predictions.json',hashes([RUN/(z['name']+'.json') for z in schedule_list]))
if __name__=='__main__':main('--smoke' in sys.argv)
