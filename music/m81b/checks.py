from pathlib import Path
import csv
import numpy as np
from bench import ROOT,save,digest
from candidates import read


def table(p,rows):
    rows=list(rows)
    if not rows:
        return
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def existing(dst):
    from corpus import FOLD
    root=ROOT/"work"
    rows=list(csv.DictReader((root/"a3-1b/reproduction.csv").open(encoding="utf-8-sig")))
    assert len(rows)==38 and {r["id"] for r in rows}==set(FOLD) and len(FOLD)==34
    arr=[]
    for r in rows:
        k=r["id"]
        slot=int(r["slot"])
        assert slot in (5,6) and int(r["fold"])==FOLD[k]
        a=np.load(root/f"frames/augmented-{k}-{slot}.npy",allow_pickle=False)
        s=np.load(root/f"features/{k}-stems.npy",allow_pickle=False)[:,:,4]
        t=a[a[:,1]>=float(r["threshold"]),0]
        assert len(a)==int(r["peaks"]) and len(t)==int(r["base"]) and s.shape==(int(r["frames"]),4)
        assert np.isfinite(s).all() and s.min()>=0
        q=np.percentile(s,99,axis=0)
        x=np.max(s/np.where(q>0,q,np.inf),axis=1)
        j=np.rint(t*100).astype(int)
        supported=np.max(x[np.clip(j[:,None]+np.arange(-1,2),0,len(x)-1)],axis=1)>=.5
        arr.append(dict(id=k,slot=slot,peaks=len(a),selected=len(t),flux_support=int(sum(supported))))
    assert sum(r["selected"] for r in arr)==34703
    table(dst/"m3_local.csv",arr)


def check(out,dst,ym):
    here=Path(__file__).parent
    for f,h in read(out/"inputs.json").items():
        assert digest((here if f.endswith((".md",".py")) else out)/f)==h
    clock=read(out/"clock.json")
    assert all(clock["errors"][str(sr)]["max_ms"]<=1 for sr in [16000,22050,44100])
    resources=[]
    freeze={p.name:digest(p) for p in list(here.glob("*.py"))+[here/"protocol.md"]}
    for folder in (ym,"bp-cpu","dsh-cpu","demucs-cuda","stems-cpu"):
        d=out/folder
        m,r=read(d/"run.json"),read(d/"resources.json")
        freeze[folder]=digest(d/"run.json")
        assert r["exit_code"]==0 and r["min_free"]>=3*2**30 and r["peak_gpu"]<=7*2**30
        for f,h in m["outputs"].items():
            assert digest(d/f)==h
        if folder==ym:
            assert m["keys"]==655 and not m["missing"] and not m["extra"]
        ts=[a for a in m["times"] if not a["repeat"]]
        assert len(ts)==24 and len(m["times"])==26
        wall=sum(a["wall"] for a in ts)
        resources.append(dict(engine=folder,load_s=m["startup"],first_s=ts[0]["wall"],wall_s=wall,
            cpu_s=sum(a["cpu"] for a in ts),rtf=wall/624,rss_mib=r["peak_rss"]/2**20,
            gpu_mib=r["peak_gpu"]/2**20,free_gib=r["min_free"]/2**30,
            bytes=sum(p.stat().st_size for p in d.rglob("*") if p.is_file())))
    table(dst/"backends.csv",resources)
    save(dst/"freeze.json",dict(code_and_runs=freeze,inputs=read(out/"inputs.json")))
    existing(dst)
