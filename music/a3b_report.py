"""Post-lock scoring and ranking diagnostics for A3-1B. No fitting or cut search."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve

from a3_gap import group_scores, merge, preference
from a3_score import BANDS, bootstrap, summarize
from a3_study import dump, frozen, inputs
from a3b import STEMS, check, compare_hashes, read, support, verify
from audit_onsets import save
from corpus import FOLD, digest
from frame_study import sparse_counts
from groups import assign, assess

MODELS = ("M3","A3-1","A3-1B")


def ranks(scores):
    ordered = np.sort(scores)
    return len(scores)+.5-(ordered.searchsorted(scores)+ordered.searchsorted(scores,"right"))/2


def stats(v):
    q = np.quantile(v,[0,.1,.25,.5,.75,.9,1])
    return dict(mean=float(np.mean(v)), **dict(zip(("min","p10","p25","p50","p75","p90","max"),q)))


def pr(y,s):
    precision, recall, thresholds = precision_recall_curve(y,s)
    ap = float(average_precision_score(y,s))
    np.testing.assert_allclose(ap,-np.diff(recall) @ precision[:-1],atol=1e-12)
    return ap, precision, recall, np.r_[thresholds,np.nan]


def prediction(folder, tag, win, cut):
    with np.load(folder/f"{tag}-prediction.npz") as f:
        prob,add = f["prob"],f["add"]
    np.testing.assert_array_equal(add,win[prob>cut,2])
    return prob,add


def record_groups(r,base,methods,counts,groups):
    sid, t = r["id"], r["times"]
    old_idx,orig_hit = assign(t,base)
    old = group_scores(t,base,old_idx)
    by_band = np.array(["lt40" if t[i+1]-t[i]<.04-1e-8 else "ge40" for i,j,_,_ in old])
    old_pass = np.array([ok for _,_,ok,_ in old],bool)
    old_gap = np.array([g for _,_,_,g in old],int)
    entries = [dict(id=sid,slot=r["slot"],band=by_band[n],start=t[i],end=t[j],
                    following=t[j+1]) for n,(i,j,_,_) in enumerate(old)]
    for name,add in zip(MODELS,methods):
        pred = merge(base,add)
        idx,hit = assign(t,pred)
        scores = group_scores(t,pred,idx)
        clean_pass = np.array([ok for _,_,ok,_ in scores],bool)
        gaps = np.array([g for _,_,_,g in scores],int)
        check(assess(t,pred,idx)[-1]==clean_pass.sum() and np.all(gaps>=old_gap),
              "group mismatch")
        for z,ok,num in zip(entries,clean_pass,gaps):
            z[name] = int(ok)
            z[name+"_gap"] = int(num)
        sf,sh = sparse_counts(r,pred,hit)
        for band in BANDS:
            mask = np.ones(len(old),bool) if band=="all" else by_band==band
            z = counts[sid,name,band]
            z.update(dict(groups=int(mask.sum()),passed=int(clean_pass[mask].sum()),
                          fixed=int((~old_pass & clean_pass & mask).sum()),
                          broken=int((old_pass & ~clean_pass & mask).sum()),
                          kept=int((old_pass & clean_pass & mask).sum()),
                          gap_fp=int(gaps[mask].sum()),gap_added=int((gaps-old_gap)[mask].sum()),
                          clean_before=int(((old_gap==0)&mask).sum()),
                          clean_kept=int(((old_gap==0)&(gaps==0)&mask).sum()),
                          dirty_new=int(((old_gap==0)&(gaps>0)&mask).sum())))
            if band=="all":
                z.update(dict(ref=len(t),pred=len(pred),hits=int(hit.sum()),added=len(add),
                              added_fp=int((~hit[pred.searchsorted(add)]).sum()),
                              fp_delta=int((~hit).sum()-(~orig_hit).sum()),
                              sparse_hits=int(sh),sparse_fp=int(sf)))
    groups.extend(entries)
    return old


def score_chart(work,run,r,th,policies,counts,groups):
    sid,tag,t = r["id"],r["tag"],r["times"]
    k = FOLD[sid]
    b,win,x = frozen(run,r)
    sec = win[:,2]
    cuts = [p["cut"] for p in policies[k]]
    (a,add1),(z,add2) = [prediction(f,tag,win,c) for f,c in zip((run/"replay",run),cuts)]
    old = record_groups(r,b,[[],add1,add2],counts,groups)
    # All labels, oracle membership and gap indicators are created after policy locking.
    label = preference(t,b,sec)
    with np.load(work/"a3-1"/f"{tag}-oracle.npz") as f:
        best = f["add"]
    check(np.isin(best,sec).all(),"unavailable optimum")
    bounds = [(t[j]+.025,t[j+1]-.025,g) for i,j,ok,g in old]
    times,pts = support(b,sec,np.load(work/f"features/{sid}-stems.npy"))
    joint = pts.min(axis=1)
    rank_a,rank_b = ranks(a),ranks(z)
    winners = np.argmax(pts,axis=2)
    items = []
    for n,s in enumerate(sec):
        inside = [g for lo,hi,g in bounds if lo<s<hi]
        check(not (label[n] and inside),"matched strictly inside protected gap")
        data = dict(id=sid,slot=r["slot"],song=r["folder"][7:],fold=k,
                    left=times[n,0],sec=s,right=times[n,2],peak=x[n,1],threshold=th[k],
                    positive=int(label[n]),optimal=int(s in best),gap=int(bool(inside)),
                    clean_gap=int(0 in inside),old_score=a[n],new_score=z[n],delta=z[n]-a[n],
                    old_rank=rank_a[n],new_rank=rank_b[n],rank_gain=rank_a[n]-rank_b[n],
                    candidates=len(sec),old_cut=cuts[0],new_cut=cuts[1],
                    old_pick=int(s in add1),new_pick=int(s in add2),
                    continuity=joint[n].max(),source=STEMS[joint[n].argmax()],
                    dominant="/".join(STEMS[i] for i in winners[n]))
        for i,stem in enumerate(STEMS):
            for j,part in enumerate(("left","mid","right")):
                data[stem+"_"+part]=pts[n,j,i]
            data[stem+"_min"]=joint[n,i]
        items.append(data)
    return items


def aggregate(rows,counts,dest):
    titles = {r["id"]:r["folder"][7:] for r in rows}
    totals,details = [],[]
    for band in BANDS:
        for name in MODELS:
            songs = []
            total = Counter()
            for s in sorted(FOLD):
                c = counts[s,name,band]
                total.update(c)
                songs.append(dict(title=titles[s],fold=FOLD[s],**summarize(s,name,band,c)))
            totals.append(dict(**summarize("total",name,band,total),**bootstrap(songs)))
            details.extend(songs)
    save(dest/"songs.csv",details)
    save(dest/"total.csv",totals)
    dump(dest/"summary.json",totals)
    return totals


def diagnostic(items,dest):
    y = np.array([r["positive"] for r in items],bool)
    subset = dict(all=items,positive=[r for r in items if r["positive"]],
                  negative=[r for r in items if not r["positive"]],
                  best=[r for r in items if r["optimal"]],gap=[r for r in items if r["gap"]],
                  clean_gap=[r for r in items if r["clean_gap"]])
    check(len(items)==8882 and len(subset["best"])==148,"unexpected population")
    for name in ("best","gap"):
        save(dest/(name+".csv"),subset[name])
    score_rows,stem_rows,changes,ap_rows,curves = [],[],[],[],[]
    for name,part in subset.items():
        gain = np.array([v["rank_gain"] for v in part])
        changes.append(dict(group=name,n=len(part),rank_up=int((gain>0).sum()),
                            rank_tied=int((gain==0).sum()),rank_down=int((gain<0).sum()),
                            mean_gain=gain.mean(),median_gain=np.median(gain),
                            mean_delta=np.mean([v["delta"] for v in part]),
                            up_cross=sum(v["old_score"]<=.5<v["new_score"] for v in part),
                            down_cross=sum(v["new_score"]<=.5<v["old_score"] for v in part)))
        for stem in STEMS:
            cell = {p:np.array([v[stem+"_"+p] for v in part])
                    for p in ("left","mid","right","min")}
            stem_rows.append(dict(group=name,stem=stem,n=len(part),
                **{p+"_median":np.median(col) for p,col in cell.items()},
                min_mean=cell["min"].mean(),wins=sum(v["source"]==stem for v in part)))
        for version in ("old","new"):
            s = np.array([v[version+"_score"] for v in part])
            score_rows.append(dict(group=name,version=version,n=len(s),**stats(s),
                above_half=int((s>.5).sum()),selected=sum(v[version+"_pick"] for v in part),
                median_rank=np.median([v[version+"_rank"] for v in part]),
                mean_rank=np.mean([v[version+"_rank"] for v in part])))
    for version in ("old","new"):
        s = np.array([r[version+"_score"] for r in items])
        for fold in ("all",0,1,2,3,4):
            mask = np.array([fold=="all" or v["fold"]==fold for v in items])
            ap,prec,rec,thr = pr(y[mask],s[mask])
            ap_rows.append(dict(version=version,fold=fold,n=int(mask.sum()),
                                positives=int(y[mask].sum()),negative=int((~y[mask]).sum()),
                                prevalence=y[mask].mean(),AP=ap))
            if fold=="all":
                curves.extend(dict(version=version,threshold=t if np.isfinite(t) else "",
                                   recall=r,precision=p) for t,r,p in zip(thr,rec,prec))
    for name,records in [("scores",score_rows),("support",stem_rows),("changes",changes),
                         ("ap",ap_rows),("pr",curves)]:
        save(dest/(name+".csv"),records)
    return ap_rows


def report(work,run,dest):
    verify(work,run)
    rows,th = inputs(work)
    policies,grid = {},[]
    for k in range(5):
        policies[k] = []
        for name,folder in zip(MODELS[1:],(run/"replay",run)):
            compare_hashes(folder,read(folder/f"lock-{k}.json"))
            policy = read(folder/f"policy-{k}.json")
            policies[k].append(policy)
            grid.extend(dict(method=name,fold=k,validation=policy["validation"],
                             selected=int(row["cut"]==policy["cut"]),**row) for row in policy["grid"])
    dest.mkdir(parents=True,exist_ok=False)
    save(dest/"validation.csv",grid)
    counts,groups,items = defaultdict(Counter),[],[]
    for r in rows:
        items.extend(score_chart(work,run,r,th,policies,counts,groups))
    save(dest/"groups.csv",groups)
    save(dest/"options.csv",items)
    totals = aggregate(rows,counts,dest)
    ap_rows = diagnostic(items,dest)
    base,orig,new = totals[:3]
    check((base["groups"],base["passed"],base["hits"],base["ref"],base["pred"])==
          (2422,323,23937,31327,34703) and orig["added"]==0,"A3 baseline changed")
    gates = dict(more_repairs=new["fixed"]>new["broken"],ci_positive=new["low"]>0,
                 f1_safe=new["f1"]>=base["f1"],no_gap_fp=new["gap_added"]==0,
                 clean_gaps=new["clean_before"]==new["clean_kept"],
                 not_all_abstain=any(ps[1]["cut"]<=1 for ps in policies.values()))
    dump(dest/"acceptance.json",dict(criteria=gates,passed=all(gates.values()),
         diagnostic_code=digest(Path(__file__))))
    print(new, gates, [r for r in ap_rows if r["fold"]=="all"])


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    for arg in ("work","run","dest"):
        cli.add_argument(arg,type=Path)
    report(**vars(cli.parse_args()))
