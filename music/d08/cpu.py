from study import *
import os,subprocess,time,threading,hashlib,copy
import infer as old

def process(x,tr):
    import numpy as np
    p=R/x['path']
    check(sha(p)==x['sha'],'audio')
    t0=time.perf_counter()
    buf=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file','-f','mp3','-i',str(p),
        '-ac','1','-ar','16000','-f','f32le','-'],stdout=subprocess.PIPE,timeout=30,check=True).stdout
    start=(x['start']-4)*16000
    audio=np.frombuffer(buf,'<f4')[start:start+320000].copy()
    del buf
    check(len(audio)==320000 and np.isfinite(audio).all(),'length')
    t1=time.perf_counter()
    maps,_=tr.run(audio,hop_frac=.25,batch=1)
    t2=time.perf_counter()
    check(len(maps)==6 and all(a.shape==(1000,88) and np.isfinite(a).all() for a in maps.values()),'maps')
    no=copy.copy(tr);no.th=dict(tr.th,on_nms=0)
    arrays=dict(maps)
    for tag,decoder in [('on',tr),('off',no)]:
        for key,v in decoder.notes(maps).items():
            check(np.isfinite(v).all(),'decode')
            arrays[tag+'_'+key]=v
    dst=W/(x['id']+'.npz')
    tmp=dst.with_suffix('.pending.npz')
    if not dst.exists():
        np.savez(tmp,**arrays)
        tmp.rename(dst)
    with np.load(dst,allow_pickle=False) as b:
        check(all(np.array_equal(v,b[k]) for k,v in arrays.items()),'roundtrip')
    return dict(id=x['id'],sha=sha(dst),input_sha=hashlib.sha256(audio.tobytes()).hexdigest(),
                audio_s=t1-t0,network_s=t2-t1,wall_s=time.perf_counter()-t0)

def run(mode):
    items=plan()
    check(mode in ['smoke','batch'],'mode')
    if mode=='smoke':items=items[:1]
    else:check((W/(items[0]['id']+'.json')).is_file(),'smoke first')
    code=lock([O/'plan.json',Path(__file__)])
    write(O/'infer-lock.json',code)
    todo=[]
    for x in items:
        f=W/(x['id']+'.json')
        if not f.exists():todo.append(x);continue
        v=read(f)
        check(v['code']==code and sha(f.with_suffix('.npz'))==v['sha'],'resume')
    if todo:
        os.environ.update(HF_HUB_OFFLINE='1',CUDA_VISIBLE_DEVICES='-1',DETTATO_WEIGHTS=str(DET/'weights'),
                          OMP_NUM_THREADS='4',MKL_NUM_THREADS='1')
        check(old.free()>=4.3,'free RAM <4.3 GiB')
        usage=dict(peak=0.,min_free=old.free(),device='cpu',mode=mode,processed=[])
        done=threading.Event()
        threading.Thread(target=old.monitor,args=(done,usage),daemon=True).start()
        t0=time.perf_counter()
        sys.path.insert(0,str(DET/'code/src'))
        import torch
        from dettato.transcriber import Transcriber
        torch.set_num_threads(4);torch.set_num_interop_threads(1)
        old.trim()
        tr=Transcriber.from_pretrained('cpu')
        old.trim()
        check(tr.device.type=='cpu' and tr.hop==.02 and tr.th['on_nms']==3,'model')
        usage.update(load_s=time.perf_counter()-t0,torch=torch.__version__)
        print(usage,flush=True)
        with torch.no_grad():
            for x in todo:
                v=process(x,tr)
                usage['processed'].append(v['id'])
                v.update(code=code,peak=usage['peak'],min_free=usage['min_free'])
                write(W/(x['id']+'.json'),v)
                old.trim()
                print(v['id'],round(v['wall_s'],2),round(usage['min_free'],2),round(usage['peak'],2),flush=True)
        done.set()
        usage.update(total_s=time.perf_counter()-t0)
        write(O/('resource-'+mode+'-'+str(time.time_ns())+'.json'),usage)
    if mode=='batch':write(O/'cached.json',lock([W/(x['id']+ext) for x in items for ext in ('.json','.npz')]))
if __name__=='__main__':run(sys.argv[1])
