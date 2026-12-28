"""One-shot scoring after locking the inputs, software and raw outputs."""
from collections import Counter,defaultdict
import numpy as np
from bench import save,digest
from checks import table,check
from candidates import build,read
from match import E,match,times,increments
from details import coarse,detail,extra,quiet,ratio


def evaluate(tag,task,ms,r,p,h):
    n=len(h)
    err=np.array([(p[j].t-r[i].t)*1000 for i,j in h.items()])
    off=np.array([(p[j].end-r[i].end)*1000 for i,j in h.items() if p[j].end is not None])
    return dict(**tag,task=task,ms=ms,ref=len(r),pred=len(p),tp=n,
                precision=ratio(n,len(p)),recall=ratio(n,len(r)),f1=ratio(2*n,len(r)+len(p)),
                median_ms=np.median(err) if n else None,p90abs_ms=np.percentile(abs(err),90) if n else None,
                offset_mae_ms=np.mean(abs(off)) if len(off) else None)


def pr(dst,curves,totals,main):
    rows=[]
    for (task,ms),pieces in curves.items():
        data=np.concatenate(pieces)
        data=data[np.argsort(-data[:,0])]
        j=np.flatnonzero(np.r_[data[:-1,0]!=data[1:,0],True])
        s=data[j,0]
        tp=data[:,1].cumsum()[j]
        ref=totals[task]
        precision=tp/(j+1)
        recall=tp/ref
        ap=float(np.sum(precision*np.diff(np.r_[0,recall])))
        path=dst/f"pr_{task}_{ms}.csv"
        np.savetxt(path,np.column_stack([s,j+1,tp,precision,recall]),delimiter=",",
                   header="score,proposed,tp,precision,recall",comments="",fmt=["%.10g","%d","%d","%.10g","%.10g"])
        pos=np.sum(s>=.5)-1
        assert (int(tp[pos]) if pos>=0 else 0)==sum(a["tp"] for a in main if
            a["model"]=="B0" and a["task"]==task and a["ms"]==ms)
        rows.append(dict(task=task,ms=ms,ref=ref,peaks=len(data),max_tp=int(tp[-1]),ap=ap))
    table(dst/"ap.csv",rows)


def boundary(d,k,r,yp):
    w=read(d/"windows.json")
    dec=read(d/"decoder.json")
    assert len(w)==13*13
    miss=[]
    for x,y in zip(w,w[1:]):
        if y["block"]==0:
            continue
        carry={(a["program"],a["pitch"]) for a in y["ties"]}
        for prog,pitch in x["active"]:
            if (prog,pitch) not in carry:
                t=y["origin_s"]
                cross=any(a.p==pitch and a.t<t<a.end for a in r)
                pred=any(a.p==pitch and abs(a.end-t)<1e-6 for a in yp)
                miss.append(dict(clip=k,t=t,program=prog,p=pitch,ref_spans=cross,final_end=pred))
    assert len(miss)==dec["errors"].get("Err/merging segment tie",0)
    return miss,dict(clip=k,missing=len(miss),no_eos=dec["no_eos"],
                     active=sum(len(a["active"]) for a in w if a["block"]<12),
                     span=sum(x["ref_spans"] for x in miss),errors=str(dec["errors"]))


def aggregate(dst,rows,metric,errors,conf):
    by=defaultdict(list)
    for a in rows:
        by[a["model"],a["task"],a["ms"]].append(a)
    total=[]
    for (name,task,ms),v in by.items():
        r,p,n=[sum(a[k] for a in v) for k in ("ref","pred","tp")]
        total.append(dict(model=name,task=task,ms=ms,ref=r,pred=p,tp=n,precision=ratio(n,p),
            recall=ratio(n,r),f1=ratio(2*n,r+p),macro_f1=np.mean([a["f1"] for a in v])))
    table(dst/"scores.csv",total)
    group=defaultdict(lambda:[0,0])
    for a in metric:
        v=group[a["model"],a["metric"]]
        v[0]+=a["num"]
        v[1]+=a["den"]
    table(dst/"diagnostics.csv",[dict(model=m,metric=k,num=n,den=d,value=ratio(n,d))
                                 for (m,k),(n,d) in sorted(group.items())])
    table(dst/"confusion.csv",[dict(model=m,truth=a,predicted=b,count=n) for (m,a,b),n in sorted(conf.items())])
    summary=[]
    for name in sorted({row["model"] for row in errors}):
        a=[row for row in errors if row["model"]==name]
        for key in ("error_ms","offset_ms"):
            v=np.array([row[key] for row in a if row[key] is not None])
            if len(v):
                summary.append(dict(model=name,axis=key,count=len(v),signed_median=np.median(v),
                               mae=np.mean(abs(v)),p90abs=np.percentile(abs(v),90)))
    table(dst/"errors.csv",summary)
    rng=np.random.default_rng(704)
    indices=rng.integers(0,24,(5000,24))
    contrasts=[]
    for m,b in [("B0","B1"),("B2","B1"),("Y0","B1"),("S0","B0"),("S1","B1"),("S2","B2"),
                ("B0s","B0"),("B1s","B1"),("B2s","B2")]:
        def values(model):
            return np.array([a["f1"] for a in by[model,"joint",25]])
        delta=values(m)-values(b)
        lo,hi=np.percentile(np.mean(delta[indices],axis=1),[2.5,97.5])
        contrasts.append(dict(model=m,baseline=b,diff=delta.mean(),win=int(sum(delta>0)),
            tie=int(sum(delta==0)),lose=int(sum(delta<0)),lo=lo,hi=hi))
    table(dst/"paired.csv",contrasts)


def main(out,dst):
    ym="ym-cuda" if (out/"ym-cuda/run.json").exists() else "ym-cpu"
    check(out,dst,ym)
    # Separate blind pass, cache all candidate tables and lock before loading truth.
    import json
    archive=dst/"blind"
    archive.mkdir()
    for m in read(out/"manifest.json"):
        k=m["key"]
        methods,a=build(out,k,ym)
        save(archive/(k+".json"),methods)
        np.save(archive/(k+".npy"),np.array([[e.t,e.p,e.score] for e in a]))
    save(dst/"blind_sha.json",{p.name:digest(p) for p in archive.iterdir()})
    truth=read(out/"truth.json")
    rows,metrics,errors,conf=[],[],[],Counter()
    added,loss,miss,ties,comparisons=[],[],[],[],[]
    curves,totals=defaultdict(list),Counter()
    for k,item in truth.items():
        assert all(abs(a["t"]-a["sample"]/44100)<1e-10 for a in item["events"])
        labels=[a for a in item["events"] if a["voice"]!="drums"]
        r=[E(a["t"],a["p"],a["end"],a["voice"]) for a in labels]
        drums=[E(a["t"],-1) for a in item["events"] if a["voice"]=="drums"]
        rt=times(r+drums)
        methods={m:[E(*e) for e in a] for m,a in read(archive/(k+".json")).items()}
        peaks=[E(float(t),int(p),score=float(v)) for t,p,v in np.load(archive/(k+".npy"),allow_pickle=False)]
        for task,seq in [("joint",r),("time",rt)]:
            totals[task]+=len(seq)
            for ms in (10,25,50):
                it=increments(seq,peaks,ms/1000,task=="time")
                curves[task,ms].append(np.array(list(it)))
        preds={}
        for name,seq in methods.items():
            tag=dict(clip=k,bpm=item["bpm"],noise=item["noise"],tone=item["lead"],model=name)
            pt=times(seq)
            p=[e for e in seq if e.p!=-1]
            stats=defaultdict(lambda:[0,0])
            for ms in (10,25,50):
                tol=ms/1000
                h=match(rt,pt,tol)
                rows.append(evaluate(tag,"time",ms,rt,pt,h))
                if ms==25:
                    quiet(pt,h,stats)
                if name in ("R0F","R1E"):
                    continue
                h=match(r,p,tol)
                rows.append(evaluate(tag,"joint",ms,r,p,h))
                if name=="Y0":
                    dr=[e for e in seq if e.p==-1]
                    rows.append(evaluate(tag,"drum",ms,drums,dr,match(drums,dr,tol)))
                    rows.append(evaluate(tag,"class",ms,r,p,match(r,p,tol,key=lambda e:(e.p,coarse(e.src)))))
                if ms==25:
                    detail(name,r,labels,p,h,stats,tag,errors,conf)
                    preds[name]=h
                    if name=="Y0":
                        a,b=boundary(out/ym/k,k,r,p)
                        miss.extend(a)
                        ties.append(b)
            for metric,(num,den) in stats.items():
                metrics.append(dict(**tag,metric=metric,num=num,den=den))
        for i,a in enumerate(labels):
            row=dict(clip=k,i=i,**a)
            row.update({m:int(i in h) for m,h in preds.items()})
            comparisons.append(row)
        b2=methods["B2"]
        plus,dropped,lost=extra(r,methods["B1"],b2)
        for j,category in plus:
            added.append(dict(clip=k,t=b2[j].t,p=b2[j].p,category=category))
        loss.append(dict(clip=k,dropped=dropped,lost=lost,new=len(plus)))
        print(k,"matched",flush=True)
    for fn,arr in [("per_clip",rows),("clip_metrics",metrics),("matches",errors),("added",added),
                   ("differences",loss),("missing_tie",miss),("tie_counts",ties),("coverage",comparisons)]:
        table(dst/(fn+".csv"),arr)
    aggregate(dst,rows,metrics,errors,conf)
    pr(dst,curves,totals,rows)
    save(dst/"tables_sha.json",{p.name:digest(p) for p in dst.glob("*.csv")})
