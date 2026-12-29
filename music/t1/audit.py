"""Post-lock independent checks: no fitting, threshold changes or writes."""
from collections import Counter, defaultdict
import csv
import numpy as np
from experiment import (WORK,RUN,DEST,ORIG,FOLD,read,inputs,frozen)
from experiment import (compare_hashes,verify,stage_ok,outer,inner_cache,propose,merge,
                        assign,BASE,CUTS,WIDE)
from groups import assess
from frame_study import sparse_counts

D=DEST/"verified"


def rows(p):
    with p.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def training(charts,th):
    checked=0
    for k in range(5):
        for m in "AWB":
            stage_ok(m+str(k))
        rec=rows(RUN/f"W{k}/impacts.csv")
        weights=np.load(RUN/f"W{k}/weights.npy")
        with np.load(RUN/f"A{k}/train.npz") as f:
            y=f["y"]
        assert len(y)==len(weights)==len(rec)
        # Outer validation and test rows expose only their ID in this audit.
        safe=[r if FOLD[r["id"]] not in {k,(k+1)%5} else {"id":r["id"]} for r in charts]
        by_song=Counter()
        expected=Counter()
        j=0
        for r,p in inner_cache(safe,ORIG,k):
            t=r["times"]
            b,w,_=propose(p,th[k],r["bpm"])
            ix,h=assign(t,b)
            before=assess(t,b,ix)
            for sec in w[:,2]:
                a=rec[j]
                assert (a["id"],int(a["slot"]),float(a["sec"]))==(r["id"],r["slot"],sec)
                assert FOLD[a["id"]]==int(a["training_fold"]) not in (k,(k+1)%5)
                pred=merge(b,[sec])
                idx,hit=assign(t,pred)
                now=assess(t,pred,idx)
                assert now[-1]-before[-1]==int(a["fixed"])-int(a["broken"])
                assert before[-2]-now[-2]==int(a["dirty"])
                assert int(a["positive"])==int(y[j])==int(hit.sum()-h.sum())
                if y[j]:
                    mult=3 if now[-1]>before[-1] and a["broken"]==a["gap_added"]=="0" else 1
                else:
                    mult=3 if a["fixed"]=="0" and (now[-1]<before[-1] or now[-2]<before[-2]) else 1
                assert mult==int(a["mult"]) and weights[j]==float(a["direction_weight"])
                by_song[a["id"]]+=weights[j]*2
                expected[a["id"]]+=mult
                j+=1
        assert j==len(y) and set(by_song)=={r["id"] for r in outer(charts,k)[0]}
        for a in rec:
            assert float(a["direction_weight"])==int(a["mult"])/(2*expected[a["id"]])
        assert max(abs(x-1) for x in by_song.values())<1e-12
        checked+=j
        print("independent train audit",k,j,flush=True)
    return checked


def ranking():
    opts=rows(D/"options.csv")
    curves=defaultdict(list)
    for a in rows(D/"pr.csv"):
        curves[a["scope"],a["key"],a["model"]].append(a)
    items=defaultdict(list)
    for a in opts:
        for s,key in [("all","all"),("fold",a["fold"]),("song",a["id"])]:
            items[s,key].append(a)
    assert len(curves)==80 and len(opts)==8882
    for a in rows(D/"ap.csv"):
        scope,key,m=a["scope"],a["key"],a["model"]
        records=items[scope,key]
        y=np.array([int(x["positive"]) for x in records])
        scores=np.array([float(x[m]) for x in records])
        order=np.argsort(-scores)
        end=np.flatnonzero(np.r_[np.diff(scores[order])!=0,True])
        tp=np.cumsum(y[order])[end]
        pp=tp/(end+1)
        rr=tp/sum(y)
        ap=(np.diff(np.r_[0,rr])*pp).sum()
        assert abs(ap-float(a["ap"]))<1e-12
        expected=np.column_stack((scores[order][end],pp,rr))[::-1]
        actual=curves[scope,key,m]
        assert actual[-1]["threshold"]==""
        np.testing.assert_allclose(expected,[[float(v[z]) for z in ("threshold","precision","recall")]
                                             for v in actual[:-1]],rtol=0,atol=1e-12)
    print("independent PR:",len(curves),sum(map(len,curves.values())))


def score(charts):
    policies=read(RUN/"policies.json")
    assert ("expanded" in policies)==all(p["cut"]==1.01 for p in policies["main"].values())
    for g,pol in policies.items():
        path=D/g
        for key,p in pol.items():
            assert [z["cut"] for z in p["grid"]]==(CUTS if g=="main" else WIDE)
            valid=[z for z in p["grid"] if z["f1"]>=p["grid"][-1]["f1"]]
            assert p["cut"]==sorted(valid,key=lambda z:(-z["macro"],z["gap_extra"],-z["cut"]))[0]["cut"]
        song=defaultdict(Counter)
        for r in charts:
            sid=r["id"]
            k=FOLD[sid]
            t=r["times"]
            b,w,_=frozen(BASE,r)
            for m in ("M3","A","B"):
                add=[]
                if m!="M3":
                    key=m+str(k)
                    with np.load(RUN/key/"scores.npz") as f:
                        add=w[f[r["tag"]]>pol[key]["cut"],2]
                    if m=="A":
                        with np.load(WORK/("a3-1b/"+r["tag"]+"-prediction.npz")) as prior:
                            with np.load(RUN/key/"scores.npz") as current:
                                np.testing.assert_array_equal(current[r["tag"]],prior["prob"])
                pred=merge(b,add)
                ix,h=assign(t,pred)
                z=assess(t,pred,ix)
                fp,sh=sparse_counts(r,pred,h)
                song[sid,m].update(dict(groups=z[0],passed=z[-1],clean_kept=z[-2],added=len(add),
                                        ref=len(t),pred=len(pred),hits=int(h.sum()),sparse_hits=sh,sparse_fp=fp))
        for unit in ("all","fold","song"):
            for x in rows(path/(unit+".csv")):
                if x["band"]!="all":
                    continue
                c=Counter()
                for (sid,m),v in song.items():
                    if m==x["method"] and (unit=="all" or (unit=="fold" and str(FOLD[sid])==x["key"])
                                          or (unit=="song" and sid==x["key"])):
                        c.update(v)
                assert all(int(x[k])==v for k,v in c.items())
        print(g,"policies, held-out predictions and M7 OK")


if __name__=="__main__":
    verify()
    compare_hashes(RUN,read(RUN/"seal.json"))
    compare_hashes(D,read(D/"hashes.json"))
    compare_hashes(WORK.parent,read(RUN/"a1-reconciliation.json")["hashes"])
    charts,th=inputs(WORK)
    ranking()
    score(charts)
    print("training rows checked",training(charts,th))
