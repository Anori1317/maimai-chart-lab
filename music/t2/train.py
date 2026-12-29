from pool import *

def checked():
    rows=verified()
    compare_hashes(WORK.parent,read(RUN/'gate-lock.json'))
    assert read(OUT/'gate.json')['proceed']
    return rows

def features(k,m,r,stems):
    b,w,x=load(k,m,r)
    return b,w[:,2],ex.augment(x,b,w,stems[r['id']])

def fit(rows,k,m,folder,stems):
    train,val,test=outer(rows,k)
    assert len({r['id'] for r in train+val+test})==sum(len({r['id'] for r in part}) for part in (train,val,test))
    examples,labels,names=[],[],[]
    for r in sorted(train,key=lambda a:FOLD[a['id']]):
        sid=r['id']
        assert FOLD[sid] not in (k,(k+1)%5)
        b,s,z=features(k,m,r,stems)
        examples.append(z)
        labels.append(gap.preference(r['times'],b,s))
        names.extend([sid]*len(s))
    ids,index,counts=np.unique(names,return_inverse=True,return_counts=True)
    assert set(ids)=={r['id'] for r in train}
    x,y,w=np.vstack(examples),np.concatenate(labels),1./counts[index]
    np.testing.assert_allclose(np.bincount(index,weights=w),1,atol=1e-12,rtol=0)
    old=ex.RUN/f'A{k}'
    if m=='A':
        with np.load(old/'train.npz') as f:
            for key,z in [('x',x),('y',y),('w',w)]:
                np.testing.assert_array_equal(z,f[key])
    model=ex.fit_model(x,y,w)
    vals=[]
    scores={}
    with np.load(old/'scores.npz') as ref:
        for r in val+test:
            tag=r['tag']
            b,s,z=features(k,'B',r,stems)
            prob=gap.confidence(model,z)
            scores[tag]=prob
            if m=='A':
                _,q,v=features(k,'A',r,stems)
                np.testing.assert_array_equal(gap.confidence(model,v),ref[tag])
                _,i,j=np.intersect1d(q,s,return_indices=True)
                np.testing.assert_array_equal(v[i],z[j])
                np.testing.assert_array_equal(ref[tag][i],prob[j])
            if FOLD[r['id']]==(k+1)%5:
                vals.append((r['id'],r['times'],b,s,prob))
    assert len(vals)==len(val)
    cut,grid=ex.a3b.choose_cut(vals)
    assert [v['cut'] for v in grid]==ex.CUTS
    folder.mkdir()
    np.savez(folder/'scores.npz',**scores)
    policy=dict(test=k,validation=(k+1)%5,training=sorted({FOLD[s] for s in ids}),
                pairs=len(y),positive=int(y.sum()),cut=cut,grid=grid)
    dump(folder/'policy.json',policy)
    dump(folder/'lock.json',fingerprints(folder,folder.glob('*')))
    print(m,k,len(y),int(y.sum()),cut,flush=True)

def main(smoke):
    rows=checked()
    stems={sid:np.load(WORK/f'features/{sid}-stems.npy') for sid in FOLD}
    files=[HERE/'train.py',RUN/'gate-lock.json']
    lock=RUN/'fit-lock.json'
    if not lock.exists():
        dump(lock,fingerprints(WORK.parent,files))
    compare_hashes(WORK.parent,read(lock))
    policies={}
    for k in range(1 if smoke else 5):
        for m in 'AB':
            key=m+str(k)
            folder=RUN/key
            if not (folder/'lock.json').exists():
                fit(rows,k,m,folder,stems)
            compare_hashes(folder,read(folder/'lock.json'))
            policies[key]=read(folder/'policy.json')
    if not smoke:
        assert len(policies)==10
        dump(RUN/'policies.json',policies)
        dump(RUN/'seal.json',fingerprints(RUN,[lock,RUN/'policies.json',*RUN.glob('[AB]?/lock.json')]))
        print('sealed')

if __name__=='__main__':
    main(sys.argv[1]=='smoke')
