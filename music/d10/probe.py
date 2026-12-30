"""Original calibration signals, no melody. Test both the real onsets and DSP."""
from detect import *
import threading,os,time

def signals():
    wave=np.zeros(320000,dtype='f')
    def add(frame,hz,length,decay):
        i=(frame+400)*160
        t=np.arange(round(length*16000))/16000
        y=.23*np.sin(2*np.pi*hz*t)*np.exp(-decay*t)*np.minimum(1,t/.002)*np.minimum(1,(length-t)/.015)
        wave[i:i+len(t)]+=y
    for f in [221,367,541]:add(100,f,.65,3.5)
    rng=np.random.default_rng(1010)
    for frame in range(300,324,4):
        i=(frame+400)*160
        wave[i:i+240]+=rng.normal(0,.26,240)*np.exp(-np.arange(240)/64)
    add(500,440,2,0)
    add(800,330,2,2)
    return wave,[100,*range(300,324,4),500,800]

def assess(source,events):
    arr=merge(events)
    f=[z[0]['f'] for z in arr]
    ref=signals()[1]
    found=[];fp=[];j=0
    for t in f:
        while j<len(ref) and ref[j]<t-2:j+=1
        if j<len(ref) and abs(ref[j]-t)<=2:found.append(ref[j]);j+=1
        else:fp.append(t)
    return dict(source=source,frames=f,hit=len(found),missed=sorted(set(ref)-set(found)),unmatched=fp,
                unison=sum(abs(t-100)<=2 for t in f),retrigger=sum(300<=t<=320 for t in found),
                sustain_fp=sum(503<=t<700 for t in fp),tail_fp=sum(803<=t<1000 for t in fp),
                silence_fp=sum(t<98 or 175<=t<298 or 330<=t<498 or 710<=t<798 or t>=1010 for t in fp))
def run():
    audio,ref=signals()
    out=W/'probe.npz'
    if not out.exists():
        import infer as old
        weights={k:v for k,v in read(R/'outputs/Dettato-01-cpu/lock.json').items() if '/weights/dettato/' in k}
        verify(weights)
        check(old.free()>=4.3,'RAM')
        done=threading.Event();usage=dict(min_free=old.free(),peak=0.)
        threading.Thread(target=old.monitor,args=(done,usage),daemon=True).start()
        os.environ.update(HF_HUB_OFFLINE='1',DETTATO_WEIGHTS=str(R/'work/dettato-01/weights'),CUDA_VISIBLE_DEVICES='-1')
        sys.path.insert(0,str(R/'work/dettato-01/code/src'))
        import torch
        from dettato.transcriber import Transcriber
        torch.set_num_threads(4);torch.set_num_interop_threads(1)
        old.trim();tr=Transcriber.from_pretrained('cpu');old.trim()
        with torch.no_grad():maps,_=tr.run(audio,hop_frac=.25,batch=1)
        np.savez(W/'probe.pending.npz',onset=maps['onset'],onset2=maps['onset2'])
        (W/'probe.pending.npz').rename(out)
        done.set()
        print(usage)
    with np.load(out) as data:ph=pitch(data['onset'],1)+pitch(data['onset2'],2)
    mx=mix(audio)
    result=dict(reference=ref,sha=sha(out),audio_sha=hashlib.sha256(audio.tobytes()).hexdigest(),
            tests=[assess('P',ph),assess('M',mx),assess('P+M',ph+mx)])
    write(O/'probe.json',result)
    print(result['tests'])
if __name__=='__main__':run()
