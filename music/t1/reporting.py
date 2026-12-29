"""Only reads sealed policies. Never fits or selects a cutoff."""
from collections import Counter,defaultdict
from types import FunctionType
from experiment import (RUN,BASE,DEST,ORIG,read,check,save,dump,FOLD,impact,
                        frozen,assign,merge,group_scores,fingerprints,np)
import a3b_report as prior
from a3_score import BANDS,bootstrap,summarize
from a3_gap import preference

METHODS=("M3","A","B")
record=FunctionType(prior.record_groups.__code__,dict(vars(prior),MODELS=METHODS))


def domains():
    yield "all","all",sorted(FOLD)
    for k in range(5):
        yield "fold",str(k),sorted(i for i in FOLD if FOLD[i]==k)
    for sid in sorted(FOLD):
        yield "song",sid,[sid]


def compare(rows,policies,options,scores):
    curves,ap,ranks=[],[],[]
    for scope,key,ids in domains():
        a=[v for v in options if v["id"] in ids]
        meta=dict(scope=scope,key=key)
        y=np.array([v["positive"] for v in a],bool)
        for m in "AB":
            s=np.array([v[m] for v in a])
            result,p,r,t=prior.pr(y,s)
            ap.append(dict(**meta,model=m,n=len(a),positive=int(y.sum()),ap=result))
            curves.extend(dict(**meta,model=m,threshold=t0 if np.isfinite(t0) else "",
                               precision=p0,recall=r0) for p0,r0,t0 in zip(p,r,t))
        for label in ("net","optimal","gap","clean"):
            part=[v for v in a if v[label]]
            diff=np.array([v["rank_A"]-v["rank_B"] for v in part])
            row=dict(**meta,subset=label,n=len(part),up=int(sum(diff>0)),
                     flat=int(sum(diff==0)),down=int(sum(diff<0)))
            for m in "AB":
                row["mean_rank_"+m]=np.mean([v["rank_"+m] for v in part]) if part else ""
                row["mean_score_"+m]=np.mean([v[m] for v in part]) if part else ""
                for g in policies:
                    row[g+"_"+m]=sum(v[g+"_"+m] for v in part)
            ranks.append(row)
    for name,data in [("pr",curves),("ap",ap),("rank",ranks),("options",options)]:
        save(DEST/(name+".csv"),data)


def chart(r,policies,scores):
    b,w,_=frozen(BASE,r)
    k=FOLD[r["id"]]
    t=r["times"]
    ix=assign(t,b)[0]
    old=group_scores(t,b,ix)
    s=w[:,2]
    with np.load(ORIG/(r["tag"]+"-oracle.npz")) as f:
        best=set(f["add"])
        reachable=set(f["reachable"])
    weak=np.load(BASE.parents[1]/("frames/augmented-"+r["tag"]+".npy"))
    weak=weak[weak[:,1]<read(BASE/"manifest.json")["thresholds"][str(k)],0]
    misses=[]
    for i,j,ok,g in old:
        idx=np.flatnonzero(ix[i:j+1]<0)+i
        if not ok and j not in reachable and not g and len(idx)==1 and i<idx[0]<j:
            q=t[idx[0]]
            if (abs(weak-q)<=.025).any() and not (abs(s-q)<=.025).any():
                misses.append(dict(id=r["id"],slot=r["slot"],fold=k,start=t[i],end=t[j],missing=q))
    rank={m:prior.ranks(scores[m]) for m in "AB"}
    items=[]
    for j,z in enumerate(impact(t,b,s)):
        row=dict(id=r["id"],slot=r["slot"],fold=k,sec=s[j],positive=z["positive"],
                 fixed=z["fixed"],broken=z["broken"],net=int(z["fixed"]>z["broken"]),
                 optimal=int(s[j] in best),gap=int(z["gap_added"]>0),clean=int(z["dirty"]>0))
        for m in "AB":
            row[m]=scores[m][j]
            row["rank_"+m]=rank[m][j]
            for g,pol in policies.items():
                row[g+"_"+m]=int(scores[m][j]>pol[m+str(k)]["cut"])
        items.append(row)
    np.testing.assert_array_equal([a["positive"] for a in items],preference(t,b,s))
    return items,misses


def summarize_grid(folder,counts,groups,policy,options):
    results=[]
    paired=[]
    for scope,key,ids in domains():
        meta=dict(scope=scope,key=key)
        for band in BANDS:
            selected=[g for g in groups if g["id"] in ids and (band=="all" or g["band"]==band)]
            for m in METHODS:
                songs=[]
                total=Counter()
                for sid in ids:
                    c=counts[sid,m,band]
                    total.update(c)
                    songs.append(summarize(sid,m,band,c))
                item=dict(**meta,**summarize(key,m,band,total))
                if band=="all":
                    item["released"]=sum(v[folder.name+"_"+m] for v in options
                                         if v["id"] in ids) if m!="M3" else 0
                    check(item["released"]==item["added"],"cut vs actual insert")
                if scope!="song":
                    item.update(bootstrap(songs))
                check(item["passed"]==sum(g[m] for g in selected),"passed count")
                results.append(item)
            delta=[]
            for sid in ids:
                a,b=[counts[sid,m,band] for m in "AB"]
                delta.append(dict(groups=a["groups"],net=b["passed"]-a["passed"],
                                  rate=b["passed"]/a["groups"] if a["groups"] else None))
            gain=sum(g["B"]>g["A"] for g in selected)
            loss=sum(g["B"]<g["A"] for g in selected)
            check(gain-loss==sum(r["net"] for r in delta),"paired group mismatch")
            stats=bootstrap(delta)
            stats.pop("macro")
            paired.append(dict(**meta,band=band,gained=gain,lost_groups=loss,**stats))
    for scope in ("all","fold","song"):
        subset=[r for r in results if r["scope"]==scope]
        save(folder/(scope+".csv"),subset)
    save(folder/"paired.csv",paired)
    save(folder/"groups.csv",groups)
    base,a,b=results[:3]
    check((base["groups"],base["passed"],base["clean_kept"],base["gap_fp"],base["hits"],
           base["pred"],base["ref"])==(2422,323,1249,1937,23937,34703,31327),"M3 mismatch")
    gates={}
    for m,item in (("A",a),("B",b)):
        conditions=dict(repairs=item["fixed"]>item["broken"],ci=item["low"]>0,
            f1=item["f1"]>=base["f1"],gap=item["gap_added"]==0,
            clean=item["clean_before"]==item["clean_kept"],
            active=any(policy[m+str(k)]["cut"]<=1 for k in range(5)))
        gates[m]=dict(criteria=conditions,passed=all(conditions.values()))
    dump(folder/"acceptance.json",dict(primary=folder.name=="main",**gates))


def report(rows,policies):
    DEST.mkdir()
    scores={}
    for m in "AB":
        for k in range(5):
            with np.load(RUN/f"{m}{k}/scores.npz") as z:
                for r in rows:
                    if FOLD[r["id"]]==k:
                        scores.setdefault(r["tag"],{})[m]=z[r["tag"]]
    options,missing=[],[]
    for r in rows:
        items,miss=chart(r,policies,scores[r["tag"]])
        options.extend(items)
        missing.extend(miss)
    numbers=[len(options),sum(q["positive"] for q in options),sum(q["optimal"] for q in options),
             sum(q["gap"] for q in options),sum(q["clean"] for q in options),len(missing)]
    print("outer audit",numbers,flush=True)
    check(numbers==[8882,1341,148,1065,355,203],"unexpected population")
    save(DEST/"missing203.csv",missing)
    compare(rows,policies,options,scores)
    for name,policy in policies.items():
        folder=DEST/name
        folder.mkdir()
        validation=[]
        for m in "AB":
            for k in range(5):
                p=policy[m+str(k)]
                empty=p["grid"][-1]["added_total"]
                for z in p["grid"]:
                    validation.append(dict(model=m,test=k,val=(k+1)%5,selected=int(z["cut"]==p["cut"]),
                        added=z["added_total"]-empty,f1_safe=int(z["f1"]>=p["grid"][-1]["f1"]),**z))
        save(folder/"validation.csv",validation)
        counts,groups=defaultdict(Counter),[]
        for r in rows:
            k=FOLD[r["id"]]
            b,w,_=frozen(BASE,r)
            add=[w[scores[r["tag"]][m]>policy[m+str(k)]["cut"],2] for m in "AB"]
            record(r,b,[[],*add],counts,groups)
        summarize_grid(folder,counts,groups,policy,options)
    dump(DEST/"hashes.json",fingerprints(DEST,[p for p in DEST.rglob("*") if p.is_file()]))
    print("scored",list(policies))
