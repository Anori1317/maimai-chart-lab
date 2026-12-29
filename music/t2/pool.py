import sys,inspect,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'t1'))
import experiment as ex
import a3_gap as gap
from experiment import (WORK,ORIG,BASE,FOLD,np,read,dump,save,outer,frozen,archive,
                        fingerprints,compare_hashes,digest,assign,group_scores,merge)

OUT=WORK.parent/'outputs/T2'
RUN=WORK/'t2'
protocol=HERE/'protocol.md'
assert hashlib.sha256(protocol.read_bytes()).hexdigest()=='9350770bf3eb96d587a8def28b2f7a1d40035f097d9a1f0d089a9f7987908f24'
src=inspect.getsource(gap.propose)
assert src.count('used[l:r+1]')==2
ns=dict(vars(gap))
exec(src.replace('used[l:r+1]','used[l:r]'),ns)
shared=ns['propose']

def test():
    a=np.array([[i/10,.9 if i%2==0 else .1] for i in range(7)])
    b,w,x=shared(a,.5,150)
    assert len(w)==3 and len(gap.propose(a,.5,150)[1])<3
    np.testing.assert_array_equal(w[:,2],[.1,.3,.5])
    # both neighbours already occupied, and a positive-length intersection
    used=np.zeros(8,bool)
    used[:2]=used[4:6]=True
    assert not used[2:4].any() and used[1:4].any() and used[2:5].any()
    print('endpoint tests passed',flush=True)

def path(k,m,r):
    return RUN/f'{k}{m}'/(r['tag']+'.npz')

def load(k,m,r):
    return frozen(path(k,m,r).parent,r)

def validate():
    ex.verify()
    ex.a3b.verify(WORK,BASE)
    compare_hashes(ex.RUN,read(ex.RUN/'preflight.json'))
    for k in range(5):
        ex.stage_ok('A'+str(k))
    for s in read(BASE/'protocol.json')['splits']:
        ex.check_split(s['test'],s['held_out_for_training_features'],s['detector_train'])

def lock():
    test()
    validate()
    rows=[dict(id=a['id'],slot=a['slot'],tag=f"{a['id']}-{a['slot']}",bpm=a['bpm'])
          for a in read(WORK/'features/cases.json')]
    assert len(rows)==38 and {r['id'] for r in rows}==set(FOLD)
    th=read(BASE/'manifest.json')['thresholds']
    RUN.mkdir()
    OUT.mkdir(parents=True)
    audit=[]
    for k in range(5):
        for m in 'AB':
            (RUN/f'{k}{m}').mkdir()
        train,val,testrows=outer(rows,k)
        with np.load(WORK/'stack'/archive(k)) as data:
            for r in rows:
                sid=r['id']
                i=FOLD[sid]
                role='test' if i==k else 'val' if i==(k+1)%5 else 'train'
                ids=sorted(set(range(5))-{i,k,(k+1)%5})
                if role=='train':
                    ex.check_split(k,i,ids)
                    with np.load(ORIG/f'fit-{ids[0]}-{ids[1]}.npz') as z:
                        peaks=z[sid]
                else:
                    peaks=data[sid]
                old=gap.propose(peaks,th[str(k)],r['bpm'])
                new=shared(peaks,th[str(k)],r['bpm'])
                np.testing.assert_array_equal(old[0],new[0])
                if role=='test':
                    for u,v in zip(old,frozen(BASE,r),strict=True):
                        np.testing.assert_array_equal(u,v)
                for m,(b,w,x) in zip('AB',(old,new)):
                    assert np.all(w[1:,0]>=w[:-1,1]) and len(set(w[:,2]))==len(w)
                    np.savez(path(k,m,r),base=b,windows=w,x=x)
                left,right=[set(map(tuple,z[1])) for z in (old,new)]
                assert all(any(max(l,a)<min(h,b) for a,b,_ in right-left) for l,h,_ in left-right)
                audit.append(dict(k=k,chart=r['tag'],role=role,fold=i,detectors='|'.join(map(str,ids)),
                                  old=len(left),new=len(right),gain=len(right-left),loss=len(left-right)))
        print(k,'done',flush=True)
    totals={a:sum(v[a] for v in audit if v['role']=='test') for a in ('old','new','gain','loss')}
    assert totals['old']==8882 and len(audit)==190
    save(OUT/'pools.csv',audit)
    files=[protocol,HERE/'pool.py',OUT/'pools.csv',BASE/'manifest.json',*RUN.glob('*/*.npz')]
    assert len(files)==384
    dump(RUN/'pool.json',fingerprints(WORK.parent,files))
    print('locked',totals)

def verified():
    validate()
    compare_hashes(WORK.parent,read(RUN/'pool.json'))
    return ex.inputs(WORK)[0]

if __name__=='__main__':
    (test if sys.argv[1]=='test' else lock)()
