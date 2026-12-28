"""Local adapter for the pinned YourMT3+ Space. No trainer, uploads or wandb."""
from bench import HOME,save
import sys
import hashlib
import json
import copy
import numpy as np
import soxr
from pathlib import Path
from collections import Counter


def verify_source():
    base=HOME/"yh"
    manifest=json.loads((HOME.parent/"m8-0-sources/yh.json").read_bytes())
    assert manifest["sha"]=="5e66c1ea173a8186e0d20432b841d3180cc015b5"
    blobs={f["rfilename"]:f["blobId"] for f in manifest["siblings"]}
    for p in base.rglob("*.py"):
        b=p.read_bytes()
        assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==blobs[p.relative_to(base).as_posix()]
    return base


def load_your(probe,sr,device,meta,dst,event,check):
    import argparse
    import os
    def trim_self():
        # Optional on Windows. Page out only this worker's idle pages after initialization.
        if device=="cuda" and os.environ.get("M81_TRIM_SELF")=="1":
            import ctypes
            import gc
            gc.collect()
            kernel=ctypes.WinDLL("kernel32",use_last_error=True)
            current=kernel.GetCurrentProcess
            current.restype=ctypes.c_void_p
            trim=kernel.K32EmptyWorkingSet
            trim.argtypes=[ctypes.c_void_p]
            if not trim(current()):
                raise ctypes.WinError(ctypes.get_last_error())
            meta["self_trims"]=meta.get("self_trims",0)+1
    import torch
    import transformers
    from types import ModuleType
    import textwrap
    base=verify_source()
    src=base/"amt/src"
    sys.path.insert(0,str(src))
    from utils.utils import str2bool
    from utils.task_manager import TaskManager
    from utils.event2note import merge_zipped_note_events_and_ties_to_notes as merge
    from utils.note2event import mix_notes
    from utils.note_event_dataclasses import Event,EventRange
    from utils.event_codec import FastCodec
    from utils.tokenizer import NoteEventTokenizer
    from config.config import shared_cfg
    from config.vocabulary import MT3_FULL_PLUS
    from model.init_train import update_config
    # Use the exact published parser and model class, omitting experiment logging only.
    ytext=(src/"model/ymt3.py").read_text(encoding="utf8")
    ytext=ytext.replace("import wandb\n","").replace("self.sample_table = wandb.Table(columns=columns)","self.sample_table = None")
    mod=ModuleType("model.ymt3")
    mod.__file__=str(src/"model/ymt3.py")
    sys.modules[mod.__name__]=mod
    exec(compile(ytext,mod.__file__,"exec"),mod.__dict__)
    helper=(base/"model_helper.py").read_text(encoding="utf8")
    block=helper[helper.index("    parser ="):helper.index("    # yapf: enable")]
    flags="b36_nops@last.ckpt -p 2024 -tk mc13_full_plus_256 -dec multi-t5 -nl 26 -enc perceiver-tf -sqr 1 -ff moe -wf 4 -nmoe 8 -kmoe 2 -act silu -epe rope -rp 1 -ac spec -hop 300 -atc 1 -pr 32".split()
    ns=dict(argparse=argparse,args=flags,str2bool=str2bool)
    exec(textwrap.dedent(block),ns)
    args=ns["args"]
    shared,audio,cfg=update_config(args,copy.deepcopy(shared_cfg),stage="test")
    tm=TaskManager(task_name=args.task,max_shift_steps=int(shared["TOKENIZER"]["max_shift_steps"]),
                   debug_mode=args.debug_mode)
    assert tm.num_decoding_channels==13
    path=HOME/"last.ckpt"
    check(path,"ae38e415c79efd5592dcb9b658cdb99ddb11d4c4e1eaa364cab04a052473fc25")
    allowed=[Event,EventRange,NoteEventTokenizer,TaskManager,FastCodec,np.ndarray,np.dtype,
             (np._core.multiarray.scalar,"numpy.core.multiarray.scalar"),
             (np._core.multiarray._reconstruct,"numpy.core.multiarray._reconstruct")]
    allowed.extend(type(np.dtype(t)) for t in ("int64","int32","float32","float64","bool"))
    with torch.serialization.safe_globals(allowed):
        ck=torch.load(path,weights_only=True,map_location="cpu",mmap=True)
    state={k:v for k,v in ck["state_dict"].items() if "pitchshift" not in k}
    dropped=sorted(set(ck["state_dict"])-set(state))
    del ck
    torch.manual_seed(8041)
    torch.set_float32_matmul_precision("highest")
    model=mod.YourMT3(audio_cfg=audio,model_cfg=cfg,shared_cfg=shared,optimizer=None,
                      task_manager=tm,eval_subtask_key=args.eval_subtask_key)
    result=model.load_state_dict(state,strict=True,assign=True)
    trim_self()
    model.eval().to(device)
    fs,n=audio["sample_rate"],audio["input_frames"]
    assert (fs,n,audio["hop_length"])==(16000,32767,300)
    meta.update(torch=str(torch.__version__),transformers=transformers.__version__,
                parameters=sum(v.numel() for v in model.parameters()),keys=len(state),
                missing=result.missing_keys,extra=result.unexpected_keys,ignored_training_keys=dropped,
                batch_size=1,device_actual=str(next(model.parameters()).device),sample_rate=fs,
                chunk_samples=n,step_ms=shared["TOKENIZER"]["shift_step_ms"],flags=flags)
    assert next(model.parameters()).device.type==device
    del state
    trim_self()
    labels={int(p):k for k,ps in MT3_FULL_PLUS.items() for p in ps}
    def describe(note,channel=None):
        src="drums" if note.is_drum else labels.get(int(note.program),"unknown")
        return event(note.onset,note.offset,note.pitch,src,int(note.program),note.is_drum,channel=channel)
    def unpack(he):
        return dict(program=int(he.program),drum=bool(he.is_drum),pitch=int(he.pitch),
                    time_s=he.time,on=bool(he.velocity))
    def decode(data,save_all=False):
        tok=list(data.values())
        starts=[j*n/fs for j in range(len(tok))]
        traces,by_ch,parts=[],[],[]
        errors=Counter()
        channels={}
        for ch in range(tm.num_decoding_channels):
            zipped,_,err=tm.detokenize_list_batches([x[:,ch,:] for x in tok],starts,return_events=True)
            errors.update(err)
            if save_all:
                for j,(events,ties,active,t) in enumerate(zipped):
                    traces.append(dict(channel=ch,block=j,origin_s=t,events=[unpack(e) for e in events],
                                       ties=[unpack(e) for e in ties],
                                       active=[[int(a),int(b)] for a,b in active]))
            notes,err=merge(zipped)
            errors.update(err)
            by_ch.append(notes)
            for note in notes:
                channels[id(note)]=ch
                parts.append(describe(note,ch))
        final=[describe(note,channels.get(id(note))) for note in mix_notes(by_ch)]
        if save_all:
            save(dst/"windows.json",traces)
            save(dst/"before_mix.json",parts)
            meta.update(errors=dict(errors),per_channel_notes=len(parts),n_windows=len(starts),
                        segments_without_eos=sum(int((~(t==1).any(-1)).sum()) for t in tok))
        return final
    @torch.inference_mode()
    def infer():
        a=soxr.resample(probe,sr,fs,quality="HQ")
        x=np.pad(a,(0,(-len(a))%n)).reshape(-1,1,n)
        tokens,_=model.inference_file(bsz=1,audio_segments=torch.from_numpy(x).to(device))
        data={f"tokens_{i:03d}":t for i,t in enumerate(tokens)}
        return decode(data),data
    def inspect(data):
        result=decode(data,True)
        assert result==decode(data)
        return data
    return infer,inspect
