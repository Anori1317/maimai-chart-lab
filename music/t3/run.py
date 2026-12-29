import sys,hashlib
from pathlib import Path
SRC=Path(__file__).resolve().parent
sys.path.insert(0,str(SRC.parent/'t2'))
from pool import *
from train import features

JOB=WORK/'t3'
DEST=WORK.parent/'outputs/T3'

def prepare():
    assert hashlib.sha256((SRC/'protocol.md').read_bytes()).hexdigest()=='5d04e6bd6614247ebf720f976cad4b25342d8f8bfc475bb9a575cb1c684e9149'
    rows=verified()
    compare_hashes(WORK.parent,read(RUN/'fit-lock.json'))
    compare_hashes(RUN,read(RUN/'seal.json'))
    for k in range(5):
        d=RUN/f'B{k}'
        compare_hashes(d,read(d/'lock.json'))
    return rows

def fit(rows,stems,m,k,d):
    train,val,test=outer(rows,k)
    xs,ys,names=[],[],[]
    for r in sorted(train,key=lambda a:FOLD[a['id']]):
        sid=r['id']
        assert FOLD[sid] not in (k,(k+1)%5)
        b,s,z=features(k,'B',r,stems)
        if m=='A':
            labels=gap.preference(r['times'],b,s)
        else:
            labels=np.array([v['fixed']>v['broken'] for v in ex.impact(r['times'],b,s)],bool)
        xs.append(z)
        ys.append(labels)
        names.extend([sid]*len(s))
    x,y=np.vstack(xs),np.concatenate(ys)
    ids,index,n=np.unique(names,return_inverse=True,return_counts=True)
    assert set(ids)=={r['id'] for r in train} and 0<y.sum()<len(y)
    w=1./n[index]
    np.testing.assert_allclose(np.bincount(index,weights=w),1.,atol=1e-12,rtol=0)
    signatures=[hashlib.sha256(a.tobytes()).hexdigest() for a in [x,w,np.array(names)]]
    if m=='B':
        assert signatures==read(JOB/f'A{k}/info.json')['signatures']
    positive_ids=sorted(set(np.array(names)[y].tolist()))
    model=ex.fit_model(x,y,w)
    vals=[]
    scores={}
    for r in val+test:
        b,s,z=features(k,'B',r,stems)
        prob=gap.confidence(model,z)
        scores[r['tag']]=prob
        if FOLD[r['id']]==(k+1)%5:
            vals.append((r['id'],r['times'],b,s,prob))
    cut,grid=ex.a3b.choose_cut(vals)
    policy=dict(test=k,validation=(k+1)%5,training=sorted({FOLD[s] for s in ids}),
                pairs=len(y),positive=int(y.sum()),cut=cut,grid=grid)
    if m=='A':
        ref=RUN/f'B{k}'
        assert policy==read(ref/'policy.json')
        with np.load(ref/'scores.npz') as f:
            assert set(f.files)==set(scores)
            for tag,values in scores.items():
                np.testing.assert_array_equal(values,f[tag])
    d.mkdir()
    dump(d/'policy.json',policy)
    dump(d/'info.json',dict(signatures=signatures,positive_ids=positive_ids,songs=len(ids)))
    np.savez(d/'scores.npz',**scores)
    np.save(d/'train-labels.npy',y)
    dump(d/'lock.json',fingerprints(d,d.glob('*')))
    print(m,k,len(y),int(y.sum()),len(positive_ids),cut,flush=True)

def main(smoke):
    rows=prepare()
    if not JOB.exists():
        JOB.mkdir()
        dump(JOB/'lock.json',fingerprints(WORK.parent,[SRC/'protocol.md',SRC/'run.py',
             RUN/'seal.json',RUN/'pool.json',RUN/'fit-lock.json']))
    compare_hashes(WORK.parent,read(JOB/'lock.json'))
    stems={sid:np.load(WORK/f'features/{sid}-stems.npy') for sid in FOLD}
    policies={}
    tab=[]
    for m in 'AB':
        for k in range(5):
            key=m+str(k)
            d=JOB/key
            if not (d/'lock.json').exists():
                fit(rows,stems,m,k,d)
            compare_hashes(d,read(d/'lock.json'))
            info=read(d/'info.json')
            p=policies[key]=read(d/'policy.json')
            tab.append(dict(model=m,k=k,songs=info['songs'],positive_songs=len(info['positive_ids']),
                       n=p['pairs'],positive=p['positive'],cut=p['cut']))
            if smoke:
                return
    DEST.mkdir(parents=True)
    save(DEST/'train.csv',tab)
    dump(JOB/'policies.json',policies)
    dump(JOB/'seal.json',fingerprints(WORK.parent,[JOB/'lock.json',JOB/'policies.json',
         DEST/'train.csv',*JOB.glob('[AB]?/lock.json')]))
    print('sealed',flush=True)

if __name__=='__main__':
    main(sys.argv[1]=='smoke')
