"""Post-score diagnostic tables. No new thresholds, no changes to primary scores."""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from run import bench
from checks import table
from match import E,match,times
from candidates import read


def rows(d,name):
    with (d/(name+".csv")).open(encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)


def build(out):
    dst=out/"score-cpu"
    for k,h in read(dst/"tables_sha.json").items():
        assert bench.digest(dst/k)==h
    for k,h in read(dst/"blind_sha.json").items():
        assert bench.digest(dst/"blind"/k)==h
    data=list(rows(dst,"per_clip"))
    breakdown=[]
    for dim in ["bpm","noise","tone"]:
        groups=defaultdict(list)
        for x in data:
            if x["ms"]=="25":
                groups[x["model"],x["task"],x[dim]].append(x)
        for (model,task,value),a in groups.items():
            n,p,r=[sum(int(x[k]) for x in a) for k in ("tp","pred","ref")]
            breakdown.append(dict(model=model,task=task,by=dim,value=value,ref=r,pred=p,tp=n,
                                  precision=n/p if p else None,recall=n/r,f1=2*n/(r+p)))
    table(dst/"strata.csv",breakdown)
    totals=defaultdict(lambda:[0]*6)
    for k,a in read(out/"truth.json").items():
        ref=[E(e["t"],e["p"]) for e in a["events"]]
        events={m:[E(*e) for e in v] for m,v in read(dst/"blind"/(k+".json")).items()}
        peaks=np.load(dst/"blind"/(k+".npy"),allow_pickle=False)
        for mode in ("time","joint"):
            collapse=mode=="time"
            def prepare(a):
                return times(a) if collapse else [x for x in a if x.p>=0]
            r=prepare(ref)
            K=len(prepare(events["B1"]))
            scores={}
            for t,p,s in peaks:
                pair=(t,0 if collapse else int(p))
                scores[pair]=max(s,scores.get(pair,0.))
            top=sorted(scores,key=lambda e:(-scores[e],*e))[:K]
            variants=dict(events,topK=[E(*e) for e in top])
            for base in (["B1","R0F"] if collapse else ["B1","B0"]):
                old=set(match(r,prepare(events[base])))
                for m in ("topK","B0","B1","B2","Y0","R1U","S0","S1","S2"):
                    p=prepare(variants[m])
                    h=set(match(r,p))
                    counts=[len(r),len(p),len(old),len(h),len(h-old),len(old-h)]
                    v=totals[mode,base,m]
                    for i,n in enumerate(counts):
                        v[i]+=n
    table(dst/"incremental.csv",[dict(task=t,base=b,model=m,ref=r,pred=p,original=o,hit=h,
        gained=g,lost=l,precision=h/p,recall=h/r,f1=2*h/(p+r))
        for (t,b,m),(r,p,o,h,g,l) in totals.items()])
    bench.save(dst/"extra_sha.json",{n:bench.digest(dst/n) for n in ("incremental.csv","strata.csv")})


if __name__=="__main__":
    build(Path(sys.argv[1]))
