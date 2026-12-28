"""Single-model worker. No downloading and no paths to music collections."""
from bench import HOME, ROOT, digest, save, sample_inputs
from pathlib import Path
import sys, os, time, json

now = time.perf_counter
out, case = Path(sys.argv[1]), sys.argv[2]
if case=="prepare":
    sample_inputs(out)
    sys.exit(0)

import numpy as np
import soundfile as sf
import soxr
dst = out/case
backend, device = case.split("-")
meta = {"backend":backend,"device":device,"trial_seconds":[]}
probe, sr = sf.read(out/"probe.wav", dtype="float32")
duration = len(probe)/sr


def event(t, end, pitch, source=None, program=None, drum=False, strength=None, channel=None):
    return dict(start_s=float(t), end_s=None if end is None or drum else float(end),
                duration_s=None if end is None or drum else float(end-t), pitch=int(pitch),
                is_drum=bool(drum), source=source, program=program, channel=channel,
                role=None, confidence=None, activation=strength, velocity=None)


def check(path, sha):
    if digest(path)!=sha:
        raise ValueError("digest mismatch: "+str(path))
    meta["sha256"]=sha


def basic():
    sys.path.insert(0,str(HOME/"bp"))
    import onnxruntime as ort
    if device=="cuda":
        ort.preload_dlls(directory=str(Path(sys.prefix)/"Lib/site-packages/torch/lib"))
    from basic_pitch import inference as bp
    from basic_pitch import note_creation as nc
    path=HOME/"bp/basic_pitch/saved_models/icassp_2022/nmp.onnx"
    check(path,"2c3c1d144bfa61ad236e92e169c13535c880469a12a047d4e73451f2c059a0ec")
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=4
    opt.enable_profiling=True
    opt.profile_file_prefix=str(dst/"ort")
    ep="CUDAExecutionProvider" if device=="cuda" else "CPUExecutionProvider"
    sess=ort.InferenceSession(str(path),opt,providers=[ep])
    meta.update(providers=sess.get_providers(),ort=ort.__version__)
    if sess.get_providers()[0]!=ep:
        raise RuntimeError("provider fallback")
    model=bp.Model.__new__(bp.Model)
    model.model_type=bp.Model.MODEL_TYPES.ONNX
    model.model=sess
    fs=bp.AUDIO_SAMPLE_RATE
    overlap=bp.DEFAULT_OVERLAPPING_FRAMES
    hop=bp.AUDIO_N_SAMPLES-overlap*bp.FFT_HOP
    minimum=round(bp.DEFAULT_MINIMUM_NOTE_LENGTH_MS/1000*fs/bp.FFT_HOP)
    meta.update(sample_rate=fs, hop_samples=hop, overlap_frames=overlap,minimum_frames=minimum)
    def decode(arr,length,melodia=True,infer=True):
        return nc.model_output_to_notes({k:v.copy() for k,v in arr.items()},
                    onset_thresh=bp.DEFAULT_ONSET_THRESHOLD,frame_thresh=bp.DEFAULT_FRAME_THRESHOLD,
                    min_note_len=length,infer_onsets=infer,melodia_trick=melodia)[1]
    def notes(seq):
        return [event(t,e,p,strength=float(v)) for t,e,p,v,_ in seq]
    def infer():
        a=soxr.resample(probe,sr,fs,quality="HQ")
        pad=overlap*bp.FFT_HOP//2
        raw=[model.predict(x[None,...]) for x,_ in bp.window_audio_file(np.pad(a,(pad,0)),hop)]
        arrays={k:np.concatenate([w[k] for w in raw]) for k in raw[0]}
        merged={k:bp.unwrap_output(v,len(a),overlap,hop) for k,v in arrays.items()}
        result=notes(decode(merged,minimum))
        return result,(arrays,merged)
    def inspect(data):
        arrays,merged=data
        times=nc.model_frames_to_time(len(merged["note"]))
        # Physical sample coordinates, independent of the official decoder correction.
        n=arrays["note"].shape[1]-overlap
        idx=np.arange(len(times))
        physical=(idx//n*hop+idx%n*bp.FFT_HOP)/fs
        local=[]
        for j in range(len(arrays["note"])):
            events=notes(decode({k:v[j] for k,v in arrays.items()},minimum))
            local.append(dict(window=j,origin_s=(j*hop-overlap*bp.FFT_HOP/2)/fs,events_local=events))
        save(dst/"windows.json",local)
        variants={"short_filter_off":notes(decode(merged,0)),
                  "melodia_off":notes(decode(merged,minimum,False)),
                  "direct_onsets":notes(decode(merged,minimum,False,False))}
        save(dst/"variants.json",variants)
        meta.update(frame_step=bp.FFT_HOP/fs,n_windows=len(local),frames_per_core=n,
                    max_axis_difference_ms=float(np.max(np.abs(physical-times))*1000),
                    variants={k:len(v) for k,v in variants.items()})
        profile=Path(sess.end_profiling())
        from collections import Counter
        providers=Counter(r.get("args",{}).get("provider") for r in json.loads(profile.read_bytes()))
        meta["nodes"]={k:v for k,v in providers.items() if k}
        if not providers[ep]:
            raise ValueError("no kernels on requested provider")
        return dict(**merged,**{"raw_"+k:v for k,v in arrays.items()},time_s=times,sample_axis_s=physical)
    return infer,inspect


def dsh():
    path=ROOT/"DSH/dsh-sheet-music/engine"
    check(path/"sheet_engine.py","0c936a975db8d4f05f53fda255f6c4eacdee8b7bc8b898bd804366a434f875df")
    sys.path.insert(0,str(path))
    import sheet_engine as d
    meta.update(sample_rate=d.SR,frame_step=d.HOP/d.SR,bpm=200)
    def infer():
        x=soxr.resample(probe,sr,d.SR)
        h=d.harmonic_component(x)
        f,c,s,p=d.extract_f0(h)
        smooth=d.smooth_f0(f,c)
        score=d.f0_to_notes(smooth,c,bpm=200)
        return [event(a["start"],a["start"]+a["dur"],a["midi"]) for a in score],dict(
            f0=f,conf=c,salience=s,pitch=p,smooth=smooth,envelopes=np.stack([d.onset_env(w) for w in (x,h,x-h)]))
    return infer,lambda data:data


def demucs():
    import torch
    from fractions import Fraction
    from demucs.states import load_model
    from demucs.htdemucs import HTDemucs
    from demucs.apply import apply_model
    path=ROOT/"work/torch/hub/checkpoints/955717e8-8726e21a.th"
    check(path,"8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4")
    allow=[HTDemucs,Fraction,np.dtype,np.dtypes.Float64DType,np.dtypes.Float32DType,
           (np._core.multiarray.scalar,"numpy.core.multiarray.scalar")]
    with torch.serialization.safe_globals(allow):
        net=load_model(torch.load(path,map_location="cpu",weights_only=True)).eval().to(device)
    assert net.sources==["drums","bass","other","vocals"] and net.samplerate==44100
    meta.update(sources=net.sources,sample_rate=44100)
    @torch.inference_mode()
    def infer():
        x=torch.from_numpy(soxr.resample(probe,sr,44100)).repeat(2,1)
        x=(x-x.mean())/x.std()
        y=apply_model(net,x[None],device=device,shifts=0,split=True,overlap=.25)[0]
        assert y.shape==(4,2,x.shape[-1]) and torch.isfinite(y).all()
        return [],dict(rms=y.reshape(4,2,-1,441).square().mean((1,3)).sqrt().cpu().numpy())
    return infer,lambda data:data


if backend=="ym":
    from your import load_your
    infer,inspect=load_your(probe,sr,device,meta,dst,event,check)
else:
    infer,inspect={"bp":basic,"demucs":demucs,"dsh":dsh}[backend]()
def sync():
    if device=="cuda" and backend!="bp":
        import torch
        torch.cuda.synchronize()
sync()
meta["startup"]=now()-float(os.environ["M81_START"])
print("loaded",meta,flush=True)
meta["duration"]=duration
trials=[]
def raw_arrays(data):
    if backend=="bp":
        return data[1]
    return data

for j in range(3):
    t=now()
    events,data=infer()
    sync()
    meta["trial_seconds"].append(now()-t)
    for i,r in enumerate(events):
        r["id"]=i
    trials.append(events)
    cur=raw_arrays(data)
    if not j:
        original={k:v.copy() for k,v in cur.items()}
        first=data
    if cur.keys()!=original.keys():
        raise ValueError("unstable keys")
    diffs={}
    for k,v in cur.items():
        ref=original[k]
        if v.shape!=ref.shape or not np.array_equal(np.isnan(v),np.isnan(ref)):
            diffs[k]=None
        else:
            diffs[k]=float(np.nanmax(abs(v.astype(float)-ref.astype(float)),initial=0))
    meta.setdefault("array_deltas",[]).append(diffs)
    print(j,len(events),meta["trial_seconds"][-1],flush=True)
meta.update(warm_s=float(np.mean(meta["trial_seconds"][1:])),count=len(trials[0]),
            stable_events=all(x==trials[0] for x in trials))
meta["rtf"]=meta["warm_s"]/duration
meta["startup_to_first"]=meta["startup"]+meta["trial_seconds"][0]
art=inspect(first)
if backend in ("bp","ym") and not trials[0]:
    raise RuntimeError("empty output")
meta["arrays"]={k:list(a.shape) for k,a in art.items()}
save(dst/"events.json",dict(schema="m81a.v1",input_sha256=digest(out/"probe.wav"),
                           model=backend,device=device,input_hz=sr,duration_s=duration,
                           timebase="beat_grid" if backend=="dsh" else "model_seconds",events=trials[0]))
save(dst/"trials.json",trials)
assert json.loads((dst/"trials.json").read_bytes())==trials
np.savez(dst/"features.npz",**art)
with np.load(dst/"features.npz",allow_pickle=False) as f:
    assert set(f.files)==set(art)
    for k,v in art.items():
        if np.isinf(v).any() or (np.isnan(v).any() and not (backend=="dsh" and k=="smooth")):
            raise ValueError(k)
        np.testing.assert_array_equal(f[k],v)
meta["files"]={p.name:digest(p) for p in dst.iterdir() if p.suffix in (".npz",".json")}
save(dst/"metrics.json",meta)
