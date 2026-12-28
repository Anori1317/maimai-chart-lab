"""Offline technical probes only. Each worker lives in its own process."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil
import pynvml as nv

G = 1024 ** 3
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HOME = ROOT / "work/m8-1a"
CASES = ("bp-cpu", "bp-cuda", "ym-cpu", "ym-cuda", "dsh-cpu", "demucs-cuda", "demucs-cpu")


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")


def sample_inputs(out):
    import numpy as np
    import soundfile as sf
    import soxr

    # Deterministic non-musical probing sequence. No external audio inputs.
    rate = 48000
    wav = np.zeros(rate * 13, "float32")
    markers = []
    def burst(t, length, pitch, kind):
        start, n = round(rate*t), round(rate*length)
        f = 440 * 2**((pitch-69)/12)
        x = np.arange(n) / rate
        env = np.minimum(1, x*900)*np.minimum(1, (n/rate-x)*65)
        tone = sum(np.sin(2*np.pi*f*k*x)/k for k in (1,2,3,4))
        wav[start:start+n] += .14*tone*env*(.52+.48*np.exp(-x*6))
        markers.append(dict(sample=start, start=start/rate, end=(start+n)/rate, pitch=pitch, kind=kind))
    for t in (.25, 6.65, 12.35):
        burst(t,.40,69,"anchor")
    for i,d in enumerate((.035,.065,.09,.115,.15)):
        burst(.82+.16*i,d,74,"short")
    bp_step = (43844-30*256)/22050
    y_step = 32767/16000
    for t, name in [(bp_step,"bp_edge"),(y_step,"ym_edge")]:
        burst(t,.245,65,name)
    for i in range(5):
        burst(2.48+.075*i,.048,70,"repeat")
    for p in (48,55,64):
        burst(3.12,.58,p,"poly")
    burst(3.86,2.56,57,"sustain")
    for i in range(6):
        burst(7.16+i*.19,.155,73,"repeat_slow")
    for t,name in [(y_step*4+.07,"ym_near"),(bp_step*6-.022,"bp_near")]:
        burst(t,.37,59,name)
    burst(8.88,.65,52,"overlap")
    burst(9.25,.42,52,"overlap")
    for p in (50,66,77):
        burst(10.65,.64,p,"poly")
    sf.write(out/"probe.wav",wav,rate,subtype="FLOAT")
    save(out/"markers.json", markers)
    impulses = np.zeros(rate*96,"float32")
    pos = np.array([77,12001,78724,98301,196603,617777,1452349,3000001,4607000])
    impulses[pos] = 1
    sf.write(out/"clock.wav", impulses,rate,subtype="FLOAT")
    audio, fs = sf.read(out/"clock.wav",dtype="float32")
    np.testing.assert_array_equal(np.nonzero(audio)[0],pos)
    times = pos / fs
    errors = {"roundtrip_ms": float(np.max(abs(np.rint(times*fs)/fs-times))*1000)}
    for target in (16000,22050,44100):
        z = soxr.resample(audio,fs,target,quality="HQ")
        expected = np.rint(times*target).astype(int)
        got = np.array([i-8+abs(z[i-8:i+9]).argmax() for i in expected])
        err = (got/target-times)*1000
        errors[str(target)] = dict(samples=len(z), indices=got.tolist(), errors_ms=err.tolist(),
                                   max_ms=float(abs(err).max()), drift_ms=float(err[-1]-err[0]))
        if abs(err).max()>1 or len(z)!=96*target:
            raise RuntimeError("resampling timebase error")
    save(out/"clock.json",dict(source_hz=fs, indices=pos.tolist(),errors=errors,
                                probe_sha=digest(out/"probe.wav"), clock_sha=digest(out/"clock.wav")))


def run(out, case):
    import csv
    if Path(sys.prefix).resolve() != (HOME/"env").resolve():
        raise RuntimeError("wrong environment")
    nv.nvmlInit()
    gpu = nv.nvmlDeviceGetHandleByIndex(0)
    def read():
        return psutil.virtual_memory().available, nv.nvmlDeviceGetMemoryInfo(gpu).used
    ram, vram = read()
    need = {"prepare":3.25, "bp":3.65, "ym":4.7, "dsh":3.8, "demucs":4.8}[case.split("-")[0]]
    need = max(need, {"bp-cuda":5.4, "ym-cuda":6.1, "ym-cpu":5.3, "demucs-cpu":5.1}.get(case,0))
    if case=="ym-cuda" and os.environ.get("M81_TRIM_SELF")=="1":
        need=5.35
    if ram < need*G or vram > 6*G:
        raise RuntimeError(f"preflight blocked: {ram/G:.3f} GiB available, {vram/G:.3f} GiB GPU used")
    dst = out if case=="prepare" else out/case
    dst.mkdir(parents=True,exist_ok=False)
    if case!="prepare" and digest(out/"probe.wav")!=json.loads((out/"clock.json").read_bytes())["probe_sha"]:
        raise RuntimeError("probe changed")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               OMP_NUM_THREADS="4", MKL_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               WANDB_MODE="disabled", TORCH_COMPILE_DISABLE="1", TORCHDYNAMO_DISABLE="1",
               NUMBA_CACHE_DIR=str(HOME/"numba"), TORCH_HOME=str(HOME/"torch"),
               HF_HOME=str(HOME/"hf"), CUDA_CACHE_PATH=str(HOME/"cuda"),
               PYTHONPATH="", PYTHONNOUSERSITE="1")
    if case.endswith("-cpu"):
        env["CUDA_VISIBLE_DEVICES"]="-1"
    start=time.perf_counter()
    env["M81_START"]=str(start)
    peak=0
    records=[]
    reason=None
    with (dst/"run.log").open("w",encoding="utf8") as log:
        proc = subprocess.Popen([sys.executable,"-u",str(HERE/"worker.py"),str(out),case],
                                cwd=HOME,env=env,stdout=log,stderr=subprocess.STDOUT)
        parent=psutil.Process(proc.pid)
        try:
            while proc.poll() is None:
                now=time.perf_counter()-start
                avail, used = read()
                rss=0
                try:
                    family=[parent]+parent.children(recursive=True)
                    for p in family:
                        info=p.memory_info()
                        rss+=info.rss
                        peak=max(peak,getattr(info,"peak_wset",0))
                except psutil.NoSuchProcess:
                    pass
                records.append((now,avail,used,rss))
                if avail < 3.18*G or used > 7*G or now>600:
                    reason="resource guard" if now<=600 else "timeout"
                    break
                time.sleep(.045)
        finally:
            if proc.poll() is None:
                for child in parent.children(recursive=True):
                    child.kill()
                proc.kill()
            proc.wait()
    with (dst/"resources.csv").open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["seconds","system_available","gpu_used","tree_rss"])
        w.writerows(records)
    metrics=dict(exit_code=proc.returncode,stop=reason,wall=time.perf_counter()-start,
                 initial_free=ram,min_free=min(r[1] for r in records),initial_gpu=vram,
                 peak_gpu=max(r[2] for r in records),peak_rss=max(r[3] for r in records),
                 process_peak_wset=peak, samples=len(records))
    save(dst/"resources.json",metrics)
    print(case,metrics,flush=True)
    if reason or proc.returncode:
        print((dst/"run.log").read_text(encoding="utf8")[-1700:])
        raise SystemExit(1)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    cli.add_argument("cases",nargs="+",choices=("prepare",)+CASES)
    args=cli.parse_args()
    for case in args.cases:
        run(args.out.resolve(),case)
