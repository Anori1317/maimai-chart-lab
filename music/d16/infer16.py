"""Run each model in an independent CPU-only process, resume by content hash."""
from prepare16 import *
sys.path.insert(0,str(M/'d08'))
import cpu
import infer as old

def transcribe(mode):
    cpu.plan=plan;cpu.W=W;cpu.O=O
    cpu.run(mode)

def stems():
    items=plan()
    verify(read(O/'cached.json'));verify(read(O/'infer-lock.json'))
    check(old.free()>=4.3,'RAM start')
    done=threading.Event();usage=dict(peak=0.,min_free=old.free())
    threading.Thread(target=old.monitor,args=(done,usage),daemon=True).start()
    os.environ.update(HF_HUB_OFFLINE='1',CUDA_VISIBLE_DEVICES='-1')
    sys.path.insert(0,str(M))
    import torch,extract
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    old.trim();split=extract.separator(weight,'cpu');old.trim()
    files=[O/'cached.json',O/'infer-lock.json',O/'engine-lock.json']
    for x in items:
        i=x['id'];f=W/(i+'-stems.npy');r=f.with_suffix('.json')
        if not r.exists():
            t=time.perf_counter();a=(x['start']-4)*44100
            path=W/(i+'.wav')
            if not path.exists():
                tmp=path.with_suffix('.pending.wav')
                d.ff(['-protocol_whitelist','file','-f','mp3','-i',R/x['path'],'-af',
                   f'aresample=44100,atrim=start_sample={a}:end_sample={a+882000},asetpts=PTS-STARTPTS',
                   '-ac','2','-ar','44100','-c:a','pcm_f32le','-y',tmp])
                tmp.rename(path)
            check(np.array_equal(extract.decode(path,44100,2),extract.decode(R/x['path'],44100,2)[:,a:a+882000]),'source clip')
            z=split(path)
            check(z.shape==(2001,4,7) and np.isfinite(z).all(),'stems')
            if not f.exists():
                tmp=f.with_suffix('.pending.npy');np.save(tmp,z);tmp.rename(f)
            check(np.array_equal(np.load(f),z),'stems recovery')
            write(r,dict(sha=sha(f),audio=sha(path),elapsed=time.perf_counter()-t,**usage))
            old.trim()
            print(i,round(read(r)['elapsed'],1),round(usage['min_free'],2),flush=True)
        check(sha(f)==read(r)['sha'] and sha(W/(i+'.wav'))==read(r)['audio'],'resume')
        files.extend([f,r,W/(i+'.wav')])
    done.set()
    write(O/'cache-lock.json',lock(files))
if __name__=='__main__':
    write(O/'engine-lock.json',lock([O/'plan.json',Path(__file__)]))
    if sys.argv[1]=='drums':stems()
    else:transcribe(sys.argv[1])
