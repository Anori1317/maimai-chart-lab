from pathlib import Path
import sys,os,threading,time
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H.parent/'d13'))
from bench13 import R,W,O,M,d,lock,read,write,verify,sha,table,check,np
OUT=R/'outputs/D15';CACHE=R/'work/D15'
weight=R/'work/torch/hub/checkpoints/955717e8-8726e21a.th'
def setup():
    verify(read(O/'seal.json'));verify(read(O/'prediction-lock.json'))
    verify(read(O/'plan.json'))
    write(OUT/'plan.json',lock([H/'protocol.md',Path(__file__),M/'extract.py',weight,O/'seal.json',O/'prediction-lock.json']))
def predict():
    setup()
    import infer as guard
    check(guard.free()>=4.3,'memory')
    usage=dict(peak=0.,min_free=guard.free());done=threading.Event()
    threading.Thread(target=guard.monitor,args=(done,usage),daemon=True).start()
    os.environ.update(CUDA_VISIBLE_DEVICES='-1',HF_HUB_OFFLINE='1')
    sys.path.insert(0,str(M))
    import torch,extract
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    guard.trim();split=extract.separator(weight,'cpu');guard.trim()
    inputs=[q for q in read(W/'predictions.json') if q['pool']=='PM']
    out=[];files=[]
    for i in range(8):
        f=CACHE/f'{i}.npy';meta=f.with_suffix('.json')
        if not meta.exists():
            t=time.perf_counter()
            import wave
            wav=f.with_suffix('.wav')
            x=np.load(W/f's{i}.npy')
            if not wav.exists():
                with wave.open(str(wav),'wb') as w:
                    w.setparams((2,2,16000,0,'NONE','NONE'))
                    w.writeframes(np.repeat(np.rint(x*32767).astype('<i2'),2).tobytes())
            with wave.open(str(wav)) as w:check(w.readframes(w.getnframes())==np.repeat(np.rint(x*32767).astype('<i2'),2).tobytes(),'PCM')
            feat=split(str(wav))
            check(feat.shape==(2001,4,7) and np.isfinite(feat).all(),'shape')
            if not f.exists():np.save(f,feat)
            check(np.array_equal(np.load(f),feat),'recovery')
            write(meta,dict(sha=sha(f),seconds=time.perf_counter()-t,**usage));guard.trim()
            print(i,round(read(meta)['seconds'],2),round(usage['min_free'],2),flush=True)
        check(sha(f)==read(meta)['sha'],'resume')
        files.extend([f,meta])
        a=np.load(f)[:2000,0];dr=d.trans(a[:,4],np.expm1(a[:,6])/100,'D')
        for q in inputs:
            if q['id']!=i:continue
            near=min([abs(e['f']*10-q['ms']) for e in dr],default=99999)
            out.append(dict(id=i,ms=q['ms'],drop=q['drop'],drum_ms=near,protect=q['drop'] and near<=20))
    done.set()
    write(CACHE/'proposals.json',out)
    write(OUT/'lock.json',lock(files+[CACHE/'proposals.json',OUT/'plan.json']))
def score():
    from score11 import pair
    verify(read(OUT/'lock.json'))
    rows=[];detail=[]
    for i in range(8):
        events=read(W/f'ref{i}.json')['events'];ref=[e['ms'] for e in events]
        pp=[q for q in read(CACHE/'proposals.json') if q['id']==i]
        for tol in [25,10,50]:
            for arm in 'ABC':
                pts=[q['ms'] for q in pp if arm=='A' or not q['drop'] or arm=='C' and q['protect']]
                ms=pair(ref,pts,tol)
                if arm=='A':
                    prior=set(ms)
                    if tol==25:
                        identity={j:events[k]['kind'] for k,j in ms.items()}
                        detail.extend(dict(**q,matched=identity.get(j,'')) for j,q in enumerate(pp) if q['drop'])
                rapid=sum(events[k]['kind']=='rapid' for k in ms)
                rows.append(dict(id=i,tol=tol,arm=arm,n=len(pts),tp=len(ms),fp=len(pts)-len(ms),lost=len(prior-set(ms)),
                           end=sum(events[k]['kind'].startswith('end_') for k in ms),rapid=rapid,complete=int(rapid==6)))
    return rows,detail
if __name__=='__main__':
    if sys.argv[1]=='predict':predict()
    else:
        a,b=score()
        check(len(b)==62 and sum(bool(q['matched']) for q in b)==22,'baseline')
        table(OUT/'cases.csv',a);table(OUT/'veto.csv',b)
