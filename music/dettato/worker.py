import json,sys,os,time,hashlib,subprocess,inspect
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
HOME=ROOT/'work/dettato-01'
INPUT=ROOT/'outputs/M8-1C'
sys.path.insert(0,str(HERE.parent/'m81a'))
from bench import digest,save
def read(p):return json.loads(p.read_bytes())

def verify():
    assert digest(HERE/'protocol.md')=='ffd8e8b51e7c8ff48e2bbbbb7d348930713ee10e0227c2a5bbb551f52b43ed42'
    commit='097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a'
    git=['git','-c','safe.directory='+(HOME/'code').as_posix(),'-C',str(HOME/'code')]
    assert subprocess.check_output([*git,'rev-parse','HEAD']).decode().strip()==commit
    assert not subprocess.check_output([*git,'status','--porcelain','--','src'])
    paths=[HERE/'protocol.md',HERE/'worker.py',INPUT/'sha.json',INPUT/'bp-cpu/blind.json',HERE.parent/'m81b/match.py']
    for n in ('dettato','dettato-evidence'):
        meta=read(HOME/(n+'.json'))
        for file in ('config.json','model.safetensors'):
            path=HOME/'weights'/n/file
            f=next(v for v in meta['siblings'] if v['rfilename']==file)
            assert path.stat().st_size==f['size']
            if f.get('lfs'):
                assert digest(path)==f['lfs']['sha256']
            else:
                assert hashlib.sha1(('blob %d\0'%f['size']).encode()+path.read_bytes()).hexdigest()==f['blobId']
            paths.append(path)
    return {p.relative_to(ROOT).as_posix():digest(p) for p in paths}

def launch(out,case):
    import bench
    assert case in ('det-cuda','det-cpu')
    out.mkdir(exist_ok=False)
    save(out/'lock.json',verify())
    # Keep the original guard and telemetry. No changes to the original bench or caches.
    for name in ('probe.wav','clock.json'):
        (out/name).write_bytes((INPUT/name).read_bytes())
    src=inspect.getsource(bench.run)
    assert '"dsh":3.8' in src
    src=src.replace('"dsh":3.8','"det":4.3')
    ns=dict(vars(bench),HERE=HERE)
    exec(src,ns)
    ns['run'](out,case)
    save(out/'sealed.json',{p.name:digest(p) for p in (out/case).glob('*') if p.is_file()})

def worker(out,case):
    start=time.perf_counter()
    os.environ['DETTATO_WEIGHTS']=str(HOME/'weights')
    for name in ('HF_HOME','TORCH_HOME','CUDA_CACHE_PATH','NUMBA_CACHE_DIR'):
        os.environ[name]=str(HOME/name)
    sys.path.insert(0,str(HOME/'code/src'))
    import numpy as np,torch
    from dettato.audio import Audio
    from dettato.transcriber import Transcriber
    from dettato.evidence import EvidenceRepairer
    from copy import copy
    dev=case.split('-')[1]
    dst=out/case
    def trim():
        if sys.platform=='win32':
            import ctypes,gc
            gc.collect()
            kernel=ctypes.WinDLL("kernel32",use_last_error=True)
            kernel.GetCurrentProcess.restype=ctypes.c_void_p
            kernel.K32EmptyWorkingSet.argtypes=[ctypes.c_void_p]
            if not kernel.K32EmptyWorkingSet(kernel.GetCurrentProcess()):
                raise ctypes.WinError(ctypes.get_last_error())
    trim()
    tr=Transcriber.from_pretrained(dev)
    trim()
    er=EvidenceRepairer.from_pretrained(dev)
    trim()
    assert tr.hop==.02
    no=copy(tr)
    no.th=dict(tr.th,on_nms=0)
    def sync():
        if dev=='cuda':torch.cuda.synchronize()
    sync()
    load=time.perf_counter()-start
    print(dev,torch.__version__,load)
    bp=read(INPUT/'bp-cpu/blind.json')
    checks=read(INPUT/'sha.json')
    results={}
    with torch.no_grad():
        for key in sorted(bp):
            path=INPUT/(key+'.npy')
            assert digest(path)==checks[path.name]
            audio=np.load(path)
            now=time.perf_counter()
            x=Audio(audio,44100).at(16000)
            maps,h=tr.run(x,hop_frac=.25,batch=1,taps=('hidden',))
            sync()
            mid=time.perf_counter()
            if not results:trim()
            rep,res,info=er.from_run(tr,maps,h.pop('hidden'))
            sync()
            end=time.perf_counter()
            dn=no.notes(maps)
            z=np.hstack([maps['onset'],maps['onset2']])
            assert z.shape==(600,176) and np.isfinite(z).all()
            mask=(z[1:-1]>z[:-2])&(z[1:-1]>z[2:])&(z[1:-1]>0)
            top=np.where(mask,z[1:-1],0).max(1)
            K=len(bp[key][0])
            idx=np.argsort(-top,kind='stable')[:K]
            assert top[idx[-1]]>0 and K==len(bp[key][1])
            def times(a):return sorted(set(map(float,a['onset'])))
            results[key]=dict(D0=sorted(((idx+1)*tr.hop).tolist()),D1=times(res),Dn=times(dn),D2=times(rep),
                stage1=mid-now,stage2=end-mid,**{k:int(v) for k,v in info.items()})
            np.savez(dst/(key+'.npz'),**maps,**{'base_'+k:v for k,v in res.items()},
                     **{'repair_'+k:v for k,v in rep.items()})
            save(dst/'progress.json',results)
            if len(results)==1:trim()
            if len(results)==1:print('first',info)
    save(dst/'blind.json',dict(load=load,device=dev,torch=torch.__version__,data=results))

if __name__=='__main__':
    out=Path(sys.argv[2] if sys.argv[1]=='run' else sys.argv[1]).resolve()
    if sys.argv[1]=='run':launch(out,sys.argv[3])
    else:worker(out,sys.argv[2])
