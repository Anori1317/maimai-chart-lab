from fit import *
from metrics import evaluate,windows,assign,ratio
import itertools
S=OUT/'scores'
def emit(src,name,data):
    path=S/(name+'.json')
    if path.exists():
        guard(read(path)['source']==src,'changed inputs')
    else:dump(path,dict(source=src,rows=data))
def bundle():
    lock=read(OUT/'locked-predictions.json')
    verify(lock)
    verify(read(OUT/'fit-lock-v2.json'))
    j=jobs()
    guard(len(lock)==len(list(schedule(j)))==72,'incomplete')
    info=getdata(j)
    S.mkdir(exist_ok=True)
    code=hashes([HERE/'score.py',HERE/'metrics.py',OUT/'locked-predictions.json'])
    dump(OUT/'score-lock.json',code)
    stats={}
    conflicts=[]
    for sid,r in info.items():
        meta=read(W/(sid+'.json'))
        for slot,t in r['labels'].items():
            c=meta['labels'][slot]
            stats[sid,slot]=dict(rs=np.array(list(groups.runs(t)),dtype='i8').reshape(-1,2),
                 density=len(t)/float(r['seconds']),designer=c['designer'],level=c['level'])
        for k,l in itertools.combinations(sorted(r['labels']),2):
            a,b=r['labels'][k],r['labels'][l]
            h=int(assign(a,b)[1].sum())
            conflicts.append(dict(id=sid,group=r['group'],part=r['partition'],pair=k+l,n1=len(a),n2=len(b),
                shared=h,only_lower=len(a)-h,only_upper=len(b)-h,dice=f1(h,len(a),len(b)),jaccard=h/(len(a)+len(b)-h)))
    dump(OUT/'conflicts.json',conflicts)
    def calc(s,pred,th,tag,check):
        r=info[s]
        p,v=pred.T
        win=windows(p,v)
        out=[]
        for k,t in r['labels'].items():
            item=stats[s,k]
            d=evaluate(t,item['rs'],p,v,win,th,check)
            # Per-string oracle: suppress arbitrary unwanted peaks, test isolated string feasibility.
            d['oracle']=int(sum(assign(t[i:j+1],p[np.searchsorted(p,t[i]-.025):np.searchsorted(p,t[j]+.025,side='right')])[1].sum()==j-i+1
                for i,j in item['rs']))
            d['oracle_rate']=ratio(d['oracle'],d['runs'])
            guard(d['oracle']>=d['cap'] and d['oracle']>=d['passed'],'upper')
            out.append(dict(**tag,id=s,group=r['group'],slot=k,genre=r['genre'],bpm=float(r['bpm']),version=r['version'],
                seconds=float(r['seconds']),density=item['density'],designer=item['designer'],level=item['level'],**d))
        return out
    if not (S/'flux.json').exists():
        data=[]
        for sid,r in info.items():
            raw=np.load(W/(sid+'.npy'),mmap_mode='r')[:,14]
            ix=find_peaks(np.r_[-1,raw,-1],distance=4)[0]-1
            # Flux baseline is for coverage and ranking only. Keep every peak, no amplitude calibration.
            data+=calc(sid,np.c_[ix/100,raw[ix]],0,dict(part=r['partition'],seed=0,size=0,leaves=0,fold=-1,threshold=0),True)
        emit(code,'flux',data)
        print('flux',len(data),flush=True)
    for i,z in enumerate(schedule(j)):
        r=read(RUN/(z['name']+'.json'))
        src=RUN/(z['name']+'.npz')
        guard(z==r['job'] and digest(src)==r['sha'] and r['lock']==read(OUT/'fit-lock-v2.json'),'fit provenance')
        if (S/(z['name']+'.json')).exists():continue
        data=[]
        with np.load(src) as f:
            guard(set(f.files)=={s for s,a in info.items() if a['group'] in z['infer']},'inference coverage')
            for sid in f.files:
                part=info[sid]['partition'] if z['fold']==3 else 'oof'
                guard((info[sid]['group'] in z['train'])==(part=='train'),'leak')
                tag=dict(part=part,threshold=r['threshold'],**{k:z[k] for k in ('seed','size','leaves','fold')})
                data+=calc(sid,f[sid],r['threshold'],tag,i==0)
        emit(code,z['name'],data)
        if i%6==5:print(i+1,'of 72',peak(),mem(),flush=True)
    dump(OUT/'scored.json',hashes(sorted(S.glob('*.json'))))
if __name__=='__main__':bundle()
