import sys
import time
import json
import os
from pathlib import Path
from run import bench,HERE
from bench import save,digest,HOME,ROOT
import numpy as np
import soundfile as sf

out,case=Path(sys.argv[1]),sys.argv[2]
dst=out/case
if case=="prepare":
    from signals import make
    bench.sample_inputs(out)
    make(out)
    save(out/"inputs.json",{p.name:digest(p) for p in
         [out/"truth.json",out/"manifest.json",HERE/"protocol.md",HERE/"signals.py"]})
    sys.exit()
if case=="score-cpu":
    sys.path.insert(0,str(HERE.parent))
    from score import main
    main(out,dst)
    sys.exit()

sys.path.insert(0,str(HERE.parent))
backend,device=case.split("-")
# Import only the helper functions in the pinned M8-1A worker, no top-level trials.
src=(HERE.parent/"m81a/worker.py").read_text(encoding="utf8")
exec(src[src.index("def event("):src.index("def basic(")])
manifest=json.loads((out/"manifest.json").read_bytes())
assert [m["key"] for m in manifest]==[f"c{i:02}" for i in range(24)]
probe=np.zeros(44100*26,dtype="f")
meta={}
if backend=="ym":
    from your import load_your
    infer,inspect=load_your(probe,44100,device,meta,dst,event,check)
    def call(d,bpm):
        ev,tok=infer()
        inspect(tok)
        for name in ["windows.json","before_mix.json"]:
            (dst/name).rename(d/name)
        save(d/"decoder.json",dict(errors=meta["errors"],no_eos=meta["segments_without_eos"]))
        return ev,tok
else:
    from engines import setup
    call=setup(backend,device,probe,meta,check,out)
meta["startup"]=time.perf_counter()-float(os.environ["M81_START"])
timings=[]
for m in manifest:
    key=m["key"]
    p=out/(key+".wav")
    assert digest(p)==m["sha"]
    x,fs=sf.read(p,dtype="float32")
    assert fs==44100 and len(x)==len(probe)
    probe[:]=x
    for repeat in range(3 if key=="c00" else 1):
        d=dst/(key if not repeat else f"rep{repeat}")
        d.mkdir()
        start=time.perf_counter()
        cpu=time.process_time()
        ev,features=call(d,m["bpm"])
        cpu=time.process_time()-cpu
        elapsed=time.perf_counter()-start
        assert all(not np.isinf(v).any() and (k=="smooth" or not np.isnan(v).any()) for k,v in features.items())
        save(d/"events.json",ev)
        np.savez(d/"raw.npz",**features)
        with np.load(d/"raw.npz",allow_pickle=False) as z:
            for k,a in features.items():
                np.testing.assert_array_equal(z[k],a)
        if repeat:
            assert json.loads((dst/key/"events.json").read_bytes())==ev
            with np.load(dst/key/"raw.npz",allow_pickle=False) as z:
                for k,a in features.items():
                    np.testing.assert_array_equal(z[k],a)
        timings.append(dict(key=key,repeat=repeat,wall=elapsed,cpu=cpu))
        print(key,repeat,round(elapsed,3),flush=True)
meta.update(times=timings,outputs={f.relative_to(dst).as_posix():digest(f) for f in dst.glob("*/c*") if f.is_file()})
meta["outputs"]={f.relative_to(dst).as_posix():digest(f) for f in dst.glob("*/*") if f.is_file()}
save(dst/"run.json",meta)
