from scope import *
import subprocess,threading,psutil,gc,ctypes
from copy import copy
GB=2**30
def free():return psutil.virtual_memory().available/GB
def trim():
    gc.collect()
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.GetCurrentProcess.restype=ctypes.c_void_p
    k.K32EmptyWorkingSet.argtypes=[ctypes.c_void_p]
    check(k.K32EmptyWorkingSet(k.GetCurrentProcess()),'trim')
def monitor(done,usage):
    proc=psutil.Process()
    while not done.wait(.05):
        usage['min_free']=min(usage['min_free'],free())
        usage['peak']=max(usage['peak'],proc.memory_info().rss/GB)
        if usage['min_free']<3.18:
            print('RAM guard',usage,flush=True);os._exit(77)
def settings():
    os.environ.update(HF_HUB_OFFLINE='1',CUDA_VISIBLE_DEVICES='-1',DETTATO_WEIGHTS=str(DET/'weights'),OMP_NUM_THREADS='4',MKL_NUM_THREADS='1')
    sys.path.insert(0,str(DET/'code/src'))
    global np,torch
    import numpy as np,torch
    from dettato.transcriber import Transcriber
    from dettato.evidence import EvidenceRepairer
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    trim()
    tr=Transcriber.from_pretrained('cpu')
    trim()
    er=EvidenceRepairer.from_pretrained('cpu')
    trim()
    check(tr.hop==.02 and tr.th['on_nms']==3 and tr.th['on_th']==.25 and tr.th['v2_th']==.30,'thresholds')
    return tr,er

def decode(tr,er,maps,h):
    no=copy(tr);no.th=dict(tr.th,on_nms=0)
    repaired,base,info=er.from_run(tr,maps,h)
    res={}
    for name,notes in [('D1',base),('Dn',no.notes(maps)),('D2',repaired)]:
        for k,a in notes.items():
            check(np.isfinite(a).all(),name+k)
            res[name+'_'+k]=a
    return res,{k:int(v) for k,v in info.items()}
def replay(path,tr,er):
    with np.load(path,allow_pickle=False) as a:
        maps={k:a[k] for k in ('onset','frame','offset','onset2','frame2','offset2')}
        h=torch.from_numpy(a['hidden'])
        res,info=decode(tr,er,maps,h)
        check(all(np.array_equal(a[k],v) for k,v in res.items()),'replay')
        return info
def process(x,tr,er):
    p=R/x['path']
    check(sha(p)==x['sha'],'audio')
    t0=time.perf_counter()
    buf=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file','-f','mp3','-i',str(p),
        '-ac','1','-ar','16000','-f','f32le','-'],stdout=subprocess.PIPE,timeout=30,check=True).stdout
    start=(x['start']-4)*16000
    audio=np.frombuffer(buf,'<f4')[start:start+320000].copy()
    del buf
    check(len(audio)==320000 and np.isfinite(audio).all(),'audio length')
    t1=time.perf_counter()
    maps,taps=tr.run(audio,hop_frac=.25,batch=1,taps=('hidden',))
    t2=time.perf_counter()
    h=taps.pop('hidden')
    check(all(a.shape==(1000,88) and np.isfinite(a).all() for a in maps.values()) and h.device.type=='cpu','map')
    res,info=decode(tr,er,maps,h)
    t3=time.perf_counter()
    dst=W/(x['id']+'.npz')
    tmp=dst.with_suffix('.pending.npz')
    np.savez(tmp,hidden=h.numpy(),**maps,**res)
    del h,maps,res
    check(replay(tmp,tr,er)==info,'metadata')
    if dst.exists():
        with np.load(dst) as a,np.load(tmp) as b:check(all(np.array_equal(a[k],b[k]) for k in b.files),'orphan')
    else:tmp.rename(dst)
    return dict(id=x['id'],audio_s=t1-t0,network_s=t2-t1,decode_s=t3-t2,wall_s=time.perf_counter()-t0,
        sha=sha(dst),input_sha=hashlib.sha256(audio.tobytes()).hexdigest(),edits=info)
def run(mode):
    items=plan()
    code=lock([Path(__file__),O/'plan.json'])
    write(O/'infer-lock.json',code)
    if mode=='smoke':items=items[:1]
    elif mode=='batch':check((W/(items[0]['id']+'.json')).exists(),'smoke required')
    check(mode in ['batch','smoke','replay'],'mode')
    check(free()>=4.3,'free RAM <4.3 GiB')
    usage=dict(peak=0.,min_free=free(),device='cpu',mode=mode)
    done=threading.Event()
    threading.Thread(target=monitor,args=(done,usage),daemon=True).start()
    t0=time.perf_counter()
    tr,er=settings()
    usage.update(load_s=time.perf_counter()-t0,torch=torch.__version__)
    print('loaded',usage,flush=True)
    new=[]
    with torch.no_grad():
        for x in items:
            f=W/(x['id']+'.json');dst=f.with_suffix('.npz')
            if f.exists():
                a=read(f)
                check(a['sha']==sha(dst) and a['code']==code,'cache')
                if mode=='replay':
                    check(replay(dst,tr,er)==a['edits'],'replay')
                continue
            check(mode!='replay','missing')
            a=process(x,tr,er)
            a.update(code=code)
            write(f,a)
            new.append(x['id'])
            trim()
            print(x['id'],round(a['wall_s'],2),usage,flush=True)
    done.set()
    usage.update(total_s=time.perf_counter()-t0,processed=new)
    write(O/('resource-'+mode+'-'+str(time.time_ns())+'.json'),usage)
    if mode=='batch':write(O/'cached.json',lock([W/(x['id']+'.json') for x in items]))
if __name__=='__main__':run(sys.argv[1])
