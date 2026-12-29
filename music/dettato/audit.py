"""Recheck the cached maps without loading inference weights; post-hoc note-end diagnostic."""
from score import *
sys.path.insert(0,str(HOME/'code/src'))
from dettato.transcriber import Transcriber
from dettato.transcriber.decode import decode
from dettato.drums.infer import peaks
from types import SimpleNamespace

def test_decode():
    p=np.zeros((20,88))
    off=p.copy()
    p[3,0]=.95
    for j,n in [(5,1),(6,1),(7,2)]:
        a=p.copy()
        a[j,0]=.9
        assert len(decode(a,p,off,.02,on_nms=3))==n
        assert len(decode(a,p,off,.02,on_nms=0))==2
    a=p.copy()
    a[6,0]=.9
    assert len(peaks(a,.5)[0])==2
    off[7,0]=.8
    x=decode(p,np.ones_like(p),off,.02)
    assert np.isclose(x[0][1],.14)
    print('controlled NMS, drum gap, note-end tests OK')

def audit(out,case):
    test_decode()
    assert verify()==read(out/'lock.json')
    for r in read(HERE/'sources.json'):
        n=r['repo'].split('/')[1]
        assert r['rev']==read(HOME/(n+'.json'))['sha']
        assert digest(HOME/'weights'/n/'config.json').upper()==r['config']
        if r['tested']:assert digest(HOME/'weights'/n/'model.safetensors')==r['weights']
    th=read(HOME/'weights/dettato/config.json')['thresholds']
    sub=out/case
    for k,h in read(out/'sealed.json').items():assert digest(sub/k)==h
    saved=read(sub/'blind.json')['data']
    ref=read(INPUT/'ref.json')
    assert digest(INPUT/'ref.json')==read(INPUT/'sha.json')['ref.json']
    summary=read(out/'summary.json')
    resources=read(sub/'resources.json')
    assert resources['exit_code']==0 and resources['min_free']>=3.18*2**30 and resources['peak_gpu']<=7*2**30
    ends={'D1':{},'D2':{}}
    for key,pr in saved.items():
        t=ref[key]
        bpm=[120,150,180,200,220,250][int(key[:2])//2]
        with np.load(sub/(key+'.npz')) as f:
            for name,nms in [('D1',3),('Dn',0)]:
                raw=Transcriber.notes(SimpleNamespace(th=dict(th,on_nms=nms),hop=.02),dict(f))
                assert sorted(set(raw['onset']))==pr[name]
            local={}
            for voice in ['onset','onset2']:
                z=f[voice]
                for i,j in zip(*np.where((z[1:-1]>z[:-2])&(z[1:-1]>z[2:])&(z[1:-1]>0))):
                    local[i+1]=max(local.get(i+1,0),z[i+1,j])
            assert sorted(i*.02 for i in sorted(local,key=lambda i:(-local[i],i))[:len(pr['D0'])])==pr['D0']
            for m,prefix in [('D1','base'),('D2','repair')]:
                on,off=f[prefix+'_onset'],f[prefix+'_offset']
                times=pr[m]
                h=match([E(s,0) for s,g in t],[E(s,0) for s in times])
                for i,j in h.items():
                    # M8-1C authored nominal gate. Exclude accompaniment and ambiguous endpoints.
                    idx=np.flatnonzero(on==times[j])
                    if i<40 and len(idx)==1:
                        s,g=t[i]
                        dur=240/bpm/[8,16,24,32][g%4]*.69
                        ends[m][key,i]=float(off[idx[0]]-s-round(dur*44100)/44100)
    keys=sorted(set(ends['D1'])&set(ends['D2']))
    info={}
    for m,v in ends.items():
        err=np.array([v[k] for k in keys])*1000
        info[m]=dict(n=len(keys),median_abs_ms=float(np.median(abs(err))),bias_ms=float(np.median(err)),
                     within25=int((abs(err)<=25).sum()))
    print(info)
    save(out/'end-check.json',info)
    save(out/'audit.json',{p.relative_to(ROOT).as_posix():digest(p) for p in
         [HERE/'sources.json',HERE/'score.py',HERE/'audit.py',out/'end-check.json',out/'summary.json',
          out/'per_file.csv',out/'lock.json',out/'sealed.json']})

if __name__=='__main__':
    audit(Path(sys.argv[1]).resolve(),sys.argv[2])
