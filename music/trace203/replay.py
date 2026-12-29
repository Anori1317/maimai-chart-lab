"""Independent structural replay, then read the locked T1 subset."""
import csv
import sys
import json
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from a3_gap import propose
from pairs import grid
from corpus import FOLD,digest

ROOT=HERE.parents[2]
WORK=ROOT/"work"
BASE=WORK/"t1/base"
PRIOR=ROOT/"outputs/T1/verified"
STAGES=["outside","range","nearest","center","length","duration","beat","overlap","kept"]


def trace(peaks,cut,bpm):
    t,p=peaks.T
    ix=np.flatnonzero(p>=cut)
    b=t[ix]
    beat=grid(100,bpm)[1]*4
    steps=beat/np.array([2,3,4,6,8])
    log={int(k):dict(reason="outside",peak=t[k],score=p[k],cut=cut)
         for k in np.flatnonzero(p<cut)}
    pool=[]
    for i in range(len(b)-1):
        low=np.arange(ix[i]+1,ix[i+1])
        if not low.size:
            continue
        half=(b[i+1]-b[i])/2
        mid=b[i]+half
        errors=abs(t[low]-mid)
        selected=low[errors.argmin()]
        limit=min(.025,.3*half)+1e-8
        for k,e in zip(low,errors):
            log[k].update(left=b[i],right=b[i+1],d=half,mid=mid,error=e,
                          limit=limit,nearest=t[selected],near_ties=int(sum(errors==errors.min())),
                          geometric_ties=int(sum(abs(errors-errors.min())<1e-10)),
                          reason="range" if not .04-1e-8<=half<=.2+1e-8 else "nearest")
        k=selected
        a=log[k]
        if a["reason"]=="range":
            continue
        if a["error"]>limit:
            a["reason"]="center"
            continue
        tol=min(.024,.28*half)
        l,r=i,i+1
        while l>0 and abs(b[l]-b[l-1]-half)<=tol:
            l-=1
        while r<len(b)-1 and abs(b[r+1]-b[r]-half)<=tol:
            r+=1
        phase=abs(mid-steps*np.rint(mid/steps))
        pulse=np.maximum(abs(steps-half),phase).min()
        gates=[s for s,fail in [("length",r-l+2>12),("duration",b[r]-b[l]>4*beat),
                                 ("beat",r-l==1 and pulse>tol)] if fail]
        a.update(start=b[l],end=b[r],size=r-l+2,span_beats=(b[r]-b[l])/beat,
                 pulse=pulse,tol=tol,all_failed="|".join(gates),left_index=l,right_index=r,
                 step_ok=int(abs(steps-half).min()<=tol),phase_ok=int(min(phase)<=tol))
        if gates:
            a["reason"]=gates[0]
            continue
        pool.append((l-r,pulse,a["error"],i,int(k)))
    owner={}
    kept=[]
    for priority,(_,_,_,i,k) in enumerate(sorted(pool)):
        a=log[k]
        a["priority"]=priority
        anchors=range(a["left_index"],a["right_index"]+1)
        blockers=sorted({owner[j] for j in anchors if j in owner},key=lambda z:log[z]["priority"])
        a["blockers"]=blockers
        if blockers:
            a["reason"]="overlap"
            a["shared"]={u:[float(b[j]) for j in anchors if owner.get(j)==u] for u in blockers}
        else:
            a["reason"]="kept"
            kept.append([a["start"],a["end"],a["peak"]])
            owner.update({j:k for j in anchors})
    return b,np.array(sorted(kept,key=lambda x:x[2])).reshape(-1,3),log


def read(p):
    return json.loads(p.read_bytes())


def table(path,rows):
    if not rows:
        return
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for a in rows for k in a)))
        w.writeheader()
        w.writerows(rows)


def replay(out):
    frozen=read(BASE/"manifest.json")
    for file in ("a3_gap.py","pairs.py","corpus.py"):
        assert digest(HERE.parent/file)==frozen["code"][file]
    assert digest(WORK/"features/cases.json")==frozen["inputs"]["features/cases.json"]
    meta=[(a["id"],int(a["slot"]),a["bpm"]) for a in read(WORK/"features/cases.json")]
    assert len(set(meta))==len(meta)==38 and {s for s,_,_ in meta}==set(FOLD)
    audit=[]
    cache={}
    for sid,slot,bpm in meta:
        tag=f"{sid}-{slot}"
        k=FOLD[sid]
        cut=frozen["thresholds"][str(k)]
        file=f"frames/augmented-{tag}.npy"
        assert digest(WORK/file)==frozen["inputs"][file]
        peaks=np.load(WORK/file)
        b,w,log=trace(peaks,cut,bpm)
        orig=propose(peaks,cut,bpm)
        for v,q in zip((b,w),orig):
            np.testing.assert_array_equal(v,q)
        with np.load(BASE/(tag+".npz")) as old:
            for v,key in zip(orig,["base","windows","x"]):
                np.testing.assert_array_equal(v,old[key])
        audit.append(dict(chart=tag,fold=k,base=len(b),weak=len(log),windows=len(w),identical=True))
        cache[sid,slot]=log
    sums={key:sum(r[key] for r in audit) for key in ("base","weak","windows")}
    assert sums==dict(base=34703,weak=54962,windows=8882)
    table(out/"replay.csv",audit)
    print("prediction-only checks passed",sums,flush=True)
    return cache


def interval(ms):
    return "lt40" if ms<40-1e-5 else "40-80" if ms<80-1e-5 else "80-125" if ms<125-1e-5 else "ge125"


def main(out):
    out.mkdir(exist_ok=False)
    logs=replay(out)
    p=PRIOR/"missing203.csv"
    assert digest(p)==read(PRIOR/"hashes.json")[p.name]
    with p.open(encoding="utf-8-sig") as f:
        subset=list(csv.DictReader(f))
    assert len(subset)==203
    truth={(a["id"],int(a["slot"])):np.array(a["times"]) for a in read(WORK/"features/cases.json")}
    groups,points,edges=[],[],[]
    for group,z in enumerate(subset,1):
        sid,slot=z["id"],int(z["slot"])
        assert int(z["fold"])==FOLD[sid]
        log=logs[sid,slot]
        t=truth[sid,slot]
        s=float(z["missing"])
        start=float(z["start"])
        i,j=np.searchsorted(t,[start,s])
        assert t[i]==start and t[j]==s and start<s<float(z["end"])
        meta=dict(group=group,id=sid,slot=slot,fold=FOLD[sid],group_start=start,
                  missing=s,first_ms=round((t[i+1]-start)*1000,5),
                  interval=interval((t[i+1]-start)*1000),prev_ms=round((s-t[j-1])*1000,5))
        nearby=[k for k,a in log.items() if abs(a["peak"]-s)<=.025]
        assert all(log[k]["reason"]!="kept" for k in nearby)
        far=max((STAGES.index(log[k]["reason"]) for k in nearby),default=-1)
        last=[k for k in nearby if STAGES.index(log[k]["reason"])==far]
        groups.append(dict(**meta,count=len(nearby),reason=STAGES[far] if last else "unknown",
             ties=len(last),last="|".join(str(log[k]["peak"]) for k in last)))
        for k in nearby:
            a=log[k]
            points.append(dict(**meta,idx=k,offset_ms=(a["peak"]-s)*1000,furthest=int(k in last),
                **{key:v for key,v in a.items() if key not in ("shared","blockers")},
                blocker_count=len(a.get("blockers",[]))))
            for q in a.get("blockers",[]):
                w=log[q]
                shared=a["shared"][q]
                assert w["reason"]=="kept" and w["priority"]<a["priority"] and shared
                edges.append(dict(**meta,loser=a["peak"],start=a["start"],end=a["end"],
                   winner=w["peak"],win_start=w["start"],win_end=w["end"],win_size=w["size"],
                   win_priority=w["priority"],loser_priority=a["priority"],shared_n=len(shared),
                   shared="|".join(map(str,shared))))
    table(out/"groups.csv",groups)
    table(out/"peaks.csv",points)
    table(out/"conflicts.csv",edges)
    winners=defaultdict(list)
    for a in edges:
        winners[a["id"],a["slot"],a["winner"]].append(a)
    table(out/"winners.csv",[dict(id=i,slot=j,winner=w,targets=len(v),groups=len({a["group"] for a in v}),
           all_blocked=sum(any(logs[i,j][q]["peak"]==w for q in a.get("blockers",[]))
                           for a in logs[i,j].values())) for (i,j,w),v in winners.items()])
    stats=[]
    for unit,data in [("group",groups),("peak",points)]:
        for key,domain in [("all",["all"]),("id",sorted(FOLD)),("fold",range(5)),
                           ("interval",["lt40","40-80","80-125","ge125"])]:
            for val in domain:
                c=Counter(a["reason"] for a in data if key=="all" or a[key]==val)
                stats.append(dict(unit=unit,by=key,value=val,n=sum(c.values()),
                                  **{s:c[s] for s in STAGES+["unknown"]}))
    table(out/"summary.csv",stats)
    print(stats[0],stats[44])
    (out/"manifest.json").write_text(json.dumps({str(f.relative_to(ROOT)):digest(f)
        for f in [p,Path(__file__),BASE/"manifest.json",*out.glob("*.csv")]},indent=2),encoding="utf8")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
