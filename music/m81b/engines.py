"""Single backend per guarded process. Inputs are generated PCM or its own stems."""
import sys
from fractions import Fraction
import inspect
import json
import numpy as np
import soxr
from bench import ROOT,HOME,digest


def setup(name,device,probe,meta,check,out):
    if name=="demucs":
        import torch
        from demucs.states import load_model
        from demucs.htdemucs import HTDemucs
        from demucs.apply import apply_model
        from scipy.signal import resample_poly
        from extract import bands
        path=ROOT/"work/torch/hub/checkpoints/955717e8-8726e21a.th"
        check(path,"8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4")
        allow=[HTDemucs,Fraction,np.dtype,np.dtypes.Float64DType,np.dtypes.Float32DType,
               (np._core.multiarray.scalar,"numpy.core.multiarray.scalar")]
        with torch.serialization.safe_globals(allow):
            net=load_model(torch.load(path,map_location="cpu",weights_only=True)).eval().to(device)
        assert net.sources==["drums","bass","other","vocals"] and net.samplerate==44100
        @torch.inference_mode()
        def split(d,bpm):
            x=torch.from_numpy(probe)
            scale=x.std()
            y=((x-x.mean())/scale).repeat(2,1)
            result=apply_model(net,y[None],device=device,shifts=0,split=True,overlap=.25)[0]
            stems=result.mean(1).cpu().numpy()
            assert stems.shape==(4,len(x))
            flux=np.stack([bands(resample_poly(a,160,441))[:,14] for a in stems],axis=1)
            return [],dict(stems=stems*float(scale),flux=flux)
        return split
    if name=="dsh":
        path=ROOT/"DSH/dsh-sheet-music/engine"
        check(path/"sheet_engine.py","0c936a975db8d4f05f53fda255f6c4eacdee8b7bc8b898bd804366a434f875df")
        sys.path.insert(0,str(path))
        import sheet_engine as s
        # Copy only in memory, bypass the two grid roundings for a diagnostic.
        src=inspect.getsource(s.f0_to_notes)
        src=src.replace("start_q = round(start_t / (spb * grid)) * (spb * grid)","start_q = start_t")
        src=src.replace("dur_q = max(grid * spb, round(dur / (spb * grid)) * (spb * grid))","dur_q = dur")
        assert "dur_q = dur" in src and "start_q = start_t" in src
        ns=vars(s).copy()
        exec(src,ns)
        def run(d,bpm):
            x=soxr.resample(probe,44100,s.SR,quality="HQ")
            h=s.harmonic_component(x)
            f,c,a,p=s.extract_f0(h)
            sm=s.smooth_f0(f,c)
            def decode(fn):
                return [[float(e["start"]),int(e["midi"]),float(e["dur"])] for e in fn(sm,c,bpm=bpm)]
            return dict(R1=decode(s.f0_to_notes),R1U=decode(ns["f0_to_notes"])),dict(
                f0=f,conf=c,smooth=sm,salience=a,pitch=p,
                env=np.stack([s.onset_env(w) for w in (x,h,x-h)],axis=1))
        return run

    assert name in ("bp","stems") and device=="cpu"
    sys.path.insert(0,str(HOME/"bp"))
    import onnxruntime as ort
    from basic_pitch import inference as bp, note_creation as nc
    path=HOME/"bp/basic_pitch/saved_models/icassp_2022/nmp.onnx"
    check(path,"2c3c1d144bfa61ad236e92e169c13535c880469a12a047d4e73451f2c059a0ec")
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=4
    model=bp.Model.__new__(bp.Model)
    model.model_type=bp.Model.MODEL_TYPES.ONNX
    model.model=ort.InferenceSession(str(path),opt,providers=["CPUExecutionProvider"])
    assert model.model.get_providers()==["CPUExecutionProvider"]
    assert (bp.DEFAULT_OVERLAPPING_FRAMES,bp.AUDIO_N_SAMPLES,bp.FFT_HOP)==(30,43844,256)
    if name=="stems":
        hashes=json.loads((out/"demucs-cuda/run.json").read_bytes())["outputs"]
    def run(d,bpm):
        if name=="stems":
            fn=("c00" if d.name.startswith("rep") else d.name)+"/raw.npz"
            assert digest(out/"demucs-cuda"/fn)==hashes[fn]
            with np.load(out/"demucs-cuda"/fn,allow_pickle=False) as z:
                tracks=dict(zip(("bass","other","vocals"),z["stems"][1:]))
        else:
            tracks={"mix":probe}
        events,data={},{}
        for source,x in tracks.items():
            a=soxr.resample(x,44100,22050,quality="HQ")
            assert len(a)==26*22050
            wins=[model.predict(y[None,...]) for y,_ in bp.window_audio_file(np.pad(a,(3840,0)),36164)]
            arr={k:bp.unwrap_output(np.concatenate([w[k] for w in wins]),len(a),30,36164) for k in wins[0]}
            ts=nc.model_frames_to_time(len(arr["note"]))
            i=np.arange(len(ts))
            data.update(time=ts,sample=(i//142*36164+i%142*256)/22050)
            for k in ("onset","note","contour"):
                data[source+"_"+k]=arr[k]
            def decode(n):
                seq=nc.model_output_to_notes({k:v.copy() for k,v in arr.items()},onset_thresh=.5,
                        frame_thresh=.3,min_note_len=n,infer_onsets=True,melodia_trick=True)[1]
                return [[float(t),int(p),float(e),float(v)] for t,e,p,v,_ in seq]
            events[source]=[decode(11),decode(0)]
        return events,data
    return run
