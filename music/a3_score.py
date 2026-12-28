"""Score locked predictions without feeding test or oracle outcomes to the ranker."""
import argparse
from collections import Counter
from pathlib import Path
import json

import numpy as np

from a3_gap import group_scores, merge
from a3_study import inputs, frozen, dump
from audit_onsets import save
from corpus import FOLD, digest
from groups import assign, assess, runs
from frame_study import sparse_counts

NAMES = ("M3", "oracle", "A3-1")
BANDS = ("all", "ge40", "lt40")


def ratio(a,b):
    return a/b if b else None


def summarize(song, name, band, counts):
    result = dict(id=song, method=name, band=band, **counts,
                  net=counts["fixed"]-counts["broken"],
                  rate=ratio(counts["passed"],counts["groups"]))
    if band == "all":
        h, p, n = (counts[k] for k in ("hits","pred","ref"))
        result.update(precision=ratio(h,p), recall=ratio(h,n), f1=ratio(2*h,p+n))
    return result


def bootstrap(rows):
    valid = [r for r in rows if r["groups"]]
    if not valid:
        return dict(songs=0, won=0, tied=0, lost=0, macro=None, delta=None, low=None, high=None)
    d = np.array([r["net"]/r["groups"] for r in valid])
    draws = np.random.default_rng(704).integers(0,len(d),(5000,len(d)))
    lo, hi = np.quantile(d[draws].mean(1), [.025,.975])
    return dict(songs=len(d), won=int(sum(d>0)), tied=int(sum(d==0)), lost=int(sum(d<0)),
                macro=float(np.mean([r["rate"] for r in valid])),
                delta=float(d.mean()), low=float(lo), high=float(hi))


def score(work, out, dest):
    rows, th = inputs(work)
    manifest = json.loads((out/"manifest.json").read_bytes())
    for path,h in manifest["inputs"].items():
        if digest(work/path) != h:
            raise ValueError("changed input "+path)
    dest.mkdir(parents=True,exist_ok=False)
    by_song, groups, opts = {}, [], []
    for r in rows:
        sid, slot, t, tag = r["id"],r["slot"],r["times"],r["tag"]
        k = FOLD[sid]
        key = dict(id=sid,slot=slot,fold=k,song=r["folder"][7:])
        cut = json.loads((out/f"policy-{k}.json").read_bytes())["cut"]
        base, win, _ = frozen(out,r)
        with np.load(out/f"{tag}-oracle.npz") as f:
            best, reachable = f["add"],set(f["reachable"])
        with np.load(out/f"{tag}-prediction.npz") as f:
            actual, prob = f["add"],f["prob"]
        p = np.load(work/f"frames/augmented-{tag}.npy")
        np.testing.assert_array_equal(base,p[p[:,1]>=th[k],0])
        np.testing.assert_array_equal(actual,win[prob>cut,2])
        assert np.isin(best,win[:,2]).all() and np.isin(win[:,2],p[p[:,1]<th[k],0]).all()
        assert (win[1:,0]>win[:-1,1]).all()
        idx, old_hit = assign(t,base)
        original = group_scores(t,base,idx)
        bounds = [(t[j]+.025,t[j+1]-.025) for _,j,_,_ in original]
        all_stats = {}
        for name,add in zip(NAMES, (np.empty(0),best,actual)):
            pred = merge(base,add)
            newidx,hit = assign(t,pred)
            now = group_scores(t,pred,newidx)
            all_stats[name] = now
            assert assess(t,pred,newidx)[-1] == sum(x[2] for x in now)
            fp, sh = sparse_counts(r,pred,hit)
            add_fp = int((~hit[pred.searchsorted(add)]).sum())
            allpoints = dict(ref=len(t),pred=len(pred),hits=int(hit.sum()),added=len(add),
                             added_fp=add_fp,fp_delta=int((~hit).sum()-(~old_hit).sum()),
                             sparse_hits=int(sh),sparse_fp=int(fp))
            for band in BANDS:
                data = dict(groups=0,passed=0,fixed=0,broken=0,kept=0,gap_fp=0,
                            gap_added=0,dirty_new=0,broken_by_gap=0)
                for (i,j,old,extra),(_,_,ok,gap) in zip(original,now):
                    if band!="all" and (band=="lt40") != (t[i+1]-t[i] < .04-1e-8):
                        continue
                    data["groups"] += 1
                    data["passed"] += int(ok)
                    data["fixed"] += int(ok and not old)
                    data["broken"] += int(old and not ok)
                    data["kept"] += int(old and ok)
                    data["gap_fp"] += gap
                    data["gap_added"] += gap-extra
                    data["dirty_new"] += int(gap>0 and extra==0)
                    data["broken_by_gap"] += int(old and gap>0)
                if band=="all":
                    data.update(allpoints)
                by_song.setdefault((sid,name,band),Counter()).update(data)
        for pos,(i,j,old,extra) in enumerate(original):
            _,_,ok,gap = all_stats["A3-1"][pos]
            _,_,opt,_ = all_stats["oracle"][pos]
            missed = t[i:j+1][idx[i:j+1]<0]
            weak = p[p[:,1]<th[k],0]
            if old:
                why = "kept" if ok else ("lost_gap" if gap else "lost_inside")
            elif ok:
                why = "fixed"
            elif j in reachable:
                why = "ranking_or_cut"
            elif extra:
                why = "existing_gap_fp"
            elif not len(missed):
                why = "existing_inside_fp"
            elif any(not (abs(weak-s)<=.025).any() for s in missed):
                why = "no_weak_near_miss"
            elif any(not (abs(win[:,2]-s)<=.025).any() for s in missed):
                why = "not_proposed"
            else:
                why = "assignment_or_conflict"
            groups.append(dict(**key,start=t[i],end=t[j],next=t[j+1],n=j-i+1,
                               band="lt40" if t[i+1]-t[i] < .04-1e-8 else "ge40",
                               misses=len(missed),old=int(old),reachable=int(j in reachable),
                               oracle=int(opt),model=int(ok),old_gap=extra,new_gap=gap,
                               diagnosis=why))
        model_pred = merge(base,actual)
        model_hit = assign(t,model_pred)[1]
        for (l,h,s),q in zip(win,prob):
            chosen = s in actual
            opts.append(dict(**key,left=l,right=h,sec=s,peak=p[p[:,0].searchsorted(s),1],
                             m3_threshold=th[k],score=q,cut=cut,oracle=int(s in best),
                             model=int(chosen),hit=int(model_hit[model_pred.searchsorted(s)]) if chosen else "",
                             in_gap=int(any(a<s<b for a,b in bounds))))
    songs,total = [],[]
    for band in BANDS:
        for name in NAMES:
            subset = []
            summed = Counter()
            for s in sorted(FOLD):
                counts = by_song[s,name,band]
                summed.update(counts)
                title = next(r["folder"][7:] for r in rows if r["id"]==s)
                subset.append(dict(song=title,fold=FOLD[s],**summarize(s,name,band,counts)))
            songs.extend(subset)
            total.append(dict(**summarize("total",name,band,summed),**bootstrap(subset)))
    for file,data in [("songs",songs),("total",total),("groups",groups),("options",opts)]:
        save(dest/(file+".csv"),data)
    dump(dest/"summary.json",total)
    print("diagnosis", Counter(r["diagnosis"] for r in groups))
    for row in total:
        print(row)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for name in ("work","out","dest"):
        parser.add_argument(name,type=Path)
    score(**vars(parser.parse_args()))
