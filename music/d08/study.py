import sys,random,math,itertools,collections
from pathlib import Path
H8=Path(__file__).resolve().parent
sys.path.insert(0,str(H8.parent/'d04'))
from scope import R,M,D,DET,check,sha,rel,lock,verify,read,write,rows,table
O=R/'outputs/D08';W=R/'work/D08';Q=R/'outputs/D06'
def by(events,keys):
    key=lambda q:tuple(q[k] for k in keys.split())
    for k,rr in itertools.groupby(sorted(events,key=key),key):
        yield k,list(rr)

def count(events,radius):
    n=0
    for _,rr in by(events,'id slot'):
        start=-999
        for t in sorted(q['frame'] for q in rr):
            if t-start>radius:n+=1;start=t
    return n

def best(events,info):
    pool={}
    for (sid,),rr in by(events,'id'):
        x=info[sid]
        for a in range(4,math.floor(float(x['seconds']))-15):
            t=[q for q in rr if a*100<=q['frame']<(a+12)*100]
            k=sum(len(v)//2 for _,v in by(t,'slot seed'))
            key=(-k,-count(t,0),-len(t),a,sid)
            if k and (x['group'] not in pool or key<pool[x['group']][0]):
                pool[x['group']]=(key,dict(id=sid,group=x['group'],start=a,budget=k,events=t,
                     path=(Path(x['path'])/'track.mp3').as_posix(),sha=x['track_sha']))
    return pool

def freeze():
    O.mkdir(exist_ok=True);W.mkdir(exist_ok=True)
    upstream={}
    for folder,names in [(Q,['oof-lock.json']),(D,['split.csv','jobs.json','locked-predictions.json','features.json'])]:
        seal=read(folder/'seal.json')
        for n in names:
            p=rel(folder/n);upstream[p]=seal[p]
    verify(upstream)
    upstream.update(read(Q/'oof-lock.json'))
    verify(upstream)
    events=[q for q in read(R/'work/D06/oof.json')['events'] if q['reason']=='accept']
    ids={z['id']:z['group'] for z in rows(D/'split.csv') if z['partition']=='train' and z['format']=='DX'}
    sealed={v[2:] for v in read(M.parent/'protocols/v7-split.json')['sealed']}
    check(len(set(ids.values()))==285 and not any(k[2:] in sealed for k in ids),'partition')
    info={x['id']:x for x in read(D/'jobs.json')['active'] if x['id'] in ids}
    models=read(D/'locked-predictions.json')
    for (name,),rr in by(events,'job'):
        f=R/'work/D03/models'/(name+'.json')
        upstream[rel(f)]=models[rel(f)]
        check(sha(f)==models[rel(f)],'A lock')
        meta=read(f);z=meta['job']
        check(z['fold'] in [0,1,2] and z['size']==285 and z['leaves']==15,'OOF')
        upstream[rel(f.with_suffix('.npz'))]=meta['sha']
        for q in rr:
            g=q['group'];sid=q['id']
            check(ids[sid]==g==info[sid]['group'] and info[sid]['partition']=='train' and q['part']=='oof','input')
            check(q['ta']==meta['threshold'] and q['fold']==z['fold'] and q['seed']==z['seed'],'threshold')
            check(g in z['infer'] and g not in z['train']+z['cal'],'leak')
    pool=best(events,info)
    counts=dict(raw=len(events),groups=len({q['group'] for q in events}),eligible=len(pool),
                near=[count(events,r) for r in [0,1,2,3,5]])
    check(counts==dict(raw=701,groups=105,eligible=46,near=[592,573,573,573,573]),'inventory')
    items=[pool[g][1] for g in random.Random(808).sample(sorted(pool),24)]
    check(len(set(x['sha'] for x in items))==24,'same audio')
    for x in items:
        path=(R/x['path']).resolve()
        check(path.is_relative_to(R) and path.name=='track.mp3','path')
        upstream[rel(path)]=x['sha']
    upstream.update({k:v for k,v in read(R/'outputs/Dettato-01-cpu/lock.json').items() if '/weights/dettato/' in k})
    upstream.update(lock([Path(__file__),H8/'protocol.md',M/'d04/scope.py',M/'d04/infer.py',
                          *(DET/'code/src/dettato').rglob('*.py')]))
    verify(upstream)
    write(O/'plan.json',dict(hashes=upstream,counts=counts,items=items))
    chosen=[e for x in items for e in x['events']]
    print(counts,len(chosen),sum(x['budget'] for x in items),collections.Counter(e['slot'] for e in chosen),count(chosen,1))
def plan():
    p=read(O/'plan.json');verify(p['hashes']);return p['items']
if __name__=='__main__':freeze()
