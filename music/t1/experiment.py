"""T1: stage-by-stage replay and weighting. Never changes an existing experiment."""
import sys
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import a3b
from a3b import read, check, compare_hashes, augment
from a3_gap import confidence, group_scores, merge, propose
from a3_study import CUTS, SEED, archive, dump, frozen, inner_cache, inputs, outer
from audit_onsets import save
from corpus import FOLD, FOLDS, digest
from groups import assign

WORK = HERE.parents[2]/"work"
OLD = WORK/"a3-1b"
ORIG = WORK/"a3-1"
RUN = WORK/"t1"
BASE = RUN/"base"
DEST = WORK.parent/"outputs/T1"
WIDE = [i/100 for i in range(10,50,5)] + CUTS
assert SEED==3101 and CUTS==[i/100 for i in range(50,100,5)]+[1.01]


def fingerprints(root, files):
    return {p.relative_to(root).as_posix():digest(p) for p in files}


def lock():
    check(not DEST.exists(), "output exists")
    RUN.mkdir(exist_ok=False)
    a3b.verify(WORK,OLD)
    src=read(WORK/"features/sources.json")
    check(len(src)==34 and set(src.values())==set(FOLD) and all(len(s)==64 for s in src),
          "source groups")
    extra=[WORK/"features/sources.json",OLD/"manifest.json",OLD/"protocol.json"]
    for k in range(5):
        compare_hashes(OLD,read(OLD/f"lock-{k}.json"))
        extra.extend([OLD/f"lock-{k}.json",OLD/f"replay/train-{k}.npz"])
    extra.extend(ORIG.glob("*-oracle.npz"))
    extra.extend(OLD.glob("*.npz"))
    dump(RUN/"locked.json",dict(time=datetime.now().isoformat(),files=fingerprints(WORK,extra),
         code=fingerprints(HERE.parent,list(HERE.glob("*.py"))+[HERE/"protocol.md"]+
                           list(HERE.parent.glob("*.py"))+[HERE.parent/"cohort.json"]),
         original_inputs=read(OLD/"manifest.json")["inputs"],main=CUTS,expanded=WIDE,
         seed=SEED,multiplier=3,primary="B vs M3, main",splits=read(OLD/"protocol.json")["splits"]))
    print("locked",digest(RUN/"locked.json"),flush=True)


def verify():
    doc=read(RUN/"locked.json")
    compare_hashes(HERE.parent,doc["code"])
    compare_hashes(WORK,doc["files"])
    a3b.verify(WORK,OLD)
    for k in range(5):
        compare_hashes(OLD,read(OLD/f"lock-{k}.json"))


def check_split(k,i,detectors):
    excluded={i,k,(k+1)%5}
    check(len(excluded)==3 and sorted(detectors)==sorted(set(range(5))-excluded),"split leakage")


def preflight(rows,th):
    a3b.preflight(WORK,BASE,rows,th)
    splits=read(BASE/"protocol.json")["splits"]
    check(splits==read(RUN/"locked.json")["splits"] and len(splits)==15,"fold mismatch")
    for item in splits:
        check_split(item["test"],item["held_out_for_training_features"],item["detector_train"])
    for r in rows:
        for a,b in zip(frozen(BASE,r),frozen(OLD,r)):
            np.testing.assert_array_equal(a,b)
    dump(RUN/"preflight.json",fingerprints(RUN,[BASE/"protocol.json",BASE/"manifest.json",
                                                  BASE/"reproduction.csv"]))


def factor(positive,fixed,broken,gap,dirty):
    conflict=bool((positive and (broken or gap)) or (not positive and fixed))
    eligible=(positive and fixed>broken and not broken and not gap) or (
              not positive and (broken or dirty))
    return (3 if eligible and not conflict else 1),int(conflict)


def impact(t,b,options):
    idx,hit=assign(t,b)
    base=group_scores(t,b,idx)
    count=int(hit.sum())
    for s in options:
        pred=merge(b,[s])
        idx,hit=assign(t,pred)
        new=group_scores(t,pred,idx)
        diff=int(hit.sum())-count
        check(diff in (0,1),"unexpected match change")
        fix=broken=gap=dirty=0
        for (i,j,was,g),(ii,jj,now,gg) in zip(base,new,strict=True):
            check(i==ii and j==jj and g<=gg,"changed groups")
            fix+=int(now and not was)
            broken+=int(was and not now)
            gap+=gg-g
            dirty+=int(g==0 and gg>0)
        mult,conflict=factor(diff,fix,broken,gap,dirty)
        yield dict(positive=diff,fixed=fix,broken=broken,gap_added=gap,dirty=dirty,
                   conflict=conflict,mult=mult)


def normalize(names,raw):
    ids,index=np.unique(names,return_inverse=True)
    den=np.bincount(index,weights=raw)
    w=np.asarray(raw,dtype=float)/(2*den[index])
    np.testing.assert_allclose(np.bincount(index,weights=w*2),np.ones(len(ids)),atol=1e-12,rtol=0)
    return w


def compute_weights(rows,th,k,stems,folder):
    records=[]
    block=[]
    for r,p in inner_cache(rows,ORIG,k):
        sid=r["id"]
        i=FOLD[sid]
        check_split(k,i,sorted(set(range(5))-{i,k,(k+1)%5}))
        b,win,x=propose(p,th[k],r["bpm"])
        block.append(augment(x,b,win,stems[sid]))
        for s,z in zip(win[:,2],impact(r["times"],b,win[:,2]),strict=True):
            records.append(dict(test=k,training_fold=i,id=sid,slot=r["slot"],sec=s,**z))
    with np.load(RUN/f"A{k}/train.npz") as f:
        np.testing.assert_array_equal(np.vstack(block),f["x"])
        np.testing.assert_array_equal([r["positive"] for r in records],f["y"])
        original=f["w"]
    ids=[r["id"] for r in records]
    np.testing.assert_array_equal(normalize(ids,np.ones(len(ids)))*2,original)
    w=normalize(ids,[r["mult"] for r in records])
    for r,v in zip(records,w):
        r["direction_weight"]=v
    save(folder/"impacts.csv",records)
    np.save(folder/"weights.npy",w)
    def ess(v):
        return float(v.sum()**2/(v@v))
    summary=dict(test=k,pairs=len(records),songs=len(set(ids)),ess_A=ess(original),ess_B=ess(w))
    for name,flag in (("pos",1),("neg",0)):
        part=[r for r in records if r["positive"]==flag]
        summary[name]=len(part)
        for key in ("fixed","broken","gap_added","dirty","conflict","mult"):
            subset=[r for r in part if r[key]>(1 if key=="mult" else 0)]
            summary[name+"_"+key]=len(subset)
            if key=="mult":
                summary[name+"_songs"]=len({r["id"] for r in subset})
    summary["weighted_songs"]=len({r["id"] for r in records if r["mult"]==3})
    dump(folder/"summary.json",summary)
    print("weights",k,summary["pos_mult"],summary["neg_mult"],flush=True)


def fit_model(x,y,w):
    check(x.shape==(len(y),47) and y.dtype==bool and np.isfinite(x).all(),"training matrix")
    both=np.tile(w,2)
    np.testing.assert_array_equal(both[:len(y)],both[len(y):])
    model=a3b.ExtraTreesClassifier(n_estimators=160,min_samples_leaf=8,max_features=.4,
                                  n_jobs=1,random_state=SEED)
    return model.fit(np.vstack([x,-x]),np.r_[y,~y],sample_weight=both)


def fit(rows,th,k,stems,folder,variant):
    train,val,test=outer(rows,k)
    if variant=="A":
        x,y,w=a3b.train_data(rows,ORIG,k,th[k],stems)
        with np.load(OLD/f"replay/train-{k}.npz") as old:
            for v,key in ((x[:,:-1],"x"),(y,"y"),(w,"weights")):
                np.testing.assert_array_equal(v,old[key])
        np.savez(folder/"train.npz",x=x,y=y,w=w)
    else:
        with np.load(RUN/f"A{k}/train.npz") as f:
            x,y=f["x"],f["y"]
        w=np.load(RUN/f"W{k}/weights.npy")
    model=fit_model(x,y,w)
    half=fit_model(x,y,w*.5) if variant=="A" else None
    scores={}
    vals=[]
    with np.load(WORK/"stack"/archive(k)) as cache:
        for r in val+test:
            sid,tag=r["id"],r["tag"]
            b,win,z=propose(cache[sid],th[k],r["bpm"])
            z=augment(z,b,win,stems[sid])
            prob=confidence(model,z)
            np.testing.assert_allclose(prob+confidence(model,-z),1.)
            scores[tag]=prob
            if half is not None:
                np.testing.assert_array_equal(prob,confidence(half,z))
            if FOLD[sid]==k:
                ob,ow,ox=frozen(OLD,r)
                np.testing.assert_array_equal(z,augment(ox,ob,ow,stems[sid]))
                if variant=="A":
                    with np.load(OLD/(tag+"-prediction.npz")) as ref:
                        np.testing.assert_array_equal(prob,ref["prob"])
            else:
                vals.append((sid,r["times"],b,win[:,2],prob))
    np.savez(folder/"scores.npz",**scores)
    cut,grid=a3b.choose_cut(vals)
    policy=dict(test=k,validation=(k+1)%5,training=sorted({FOLD[r["id"]] for r in train}),
                pairs=len(y),positive=int(y.sum()),cut=cut,grid=grid)
    if variant=="A":
        check(policy==read(OLD/f"policy-{k}.json"),"policy mismatch")
    dump(folder/"policy.json",policy)
    print("locked",variant,k,len(y),int(sum(y)),cut,flush=True)


def stage_ok(label):
    path=RUN/label
    compare_hashes(path,read(path/"lock.json"))


def stage(rows,th,variant):
    stems={s:np.load(WORK/f"features/{s}-stems.npy") for s in FOLD}
    if variant=="B":
        stats=[read(RUN/f"W{k}/summary.json") for k in range(5)]
        check(sum(a["weighted_songs"] for a in stats)>0,"no eligible pairs")
    for k in range(5):
        folder=RUN/f"{variant}{k}"
        if not (folder/"lock.json").exists():
            folder.mkdir(exist_ok=True)
            check(not any(folder.iterdir()),"incomplete stage: preserve and rename "+folder.name)
            if variant=="W":
                compute_weights(rows,th,k,stems,folder)
            else:
                fit(rows,th,k,stems,folder,variant)
            dump(folder/"lock.json",fingerprints(folder,folder.glob("*")))
        stage_ok(folder.name)
    if variant=="W" and not (RUN/"weights.csv").exists():
        save(RUN/"weights.csv",[read(RUN/f"W{k}/summary.json") for k in range(5)])


def policies(rows,th):
    main={f"{m}{k}":read(RUN/f"{m}{k}/policy.json") for m in "AB" for k in range(5)}
    pair={"main":main}
    if all(a["cut"]==1.01 for a in main.values()):
        wider={}
        for key,policy in main.items():
            k=policy["test"]
            vals=[]
            with np.load(WORK/"stack"/archive(k)) as cache,np.load(RUN/key/"scores.npz") as frozen_scores:
                for r in outer(rows,k)[1]:
                    sid=r["id"]
                    b,w,_=propose(cache[sid],th[k],r["bpm"])
                    vals.append((sid,r["times"],b,w[:,2],frozen_scores[r["tag"]]))
            # Reuse the original selector with an isolated globals dictionary.
            from types import FunctionType
            select=FunctionType(a3b.choose_cut.__code__,dict(vars(a3b),CUTS=WIDE))
            cut,grid=select(vals)
            check(grid[-len(CUTS):]==policy["grid"],"changed main grid")
            wider[key]=dict(policy,cut=cut,grid=grid)
        pair["expanded"]=wider
    dump(RUN/"policies.json",pair)
    dump(RUN/"seal.json",fingerprints(RUN,[RUN/"policies.json",RUN/"locked.json",
         RUN/"preflight.json",RUN/"weights.csv",*RUN.glob("[ABW]?/lock.json")]))
    print("sealed",list(pair))


def main(action):
    if action=="lock":
        return lock()
    verify()
    rows,th=inputs(WORK)
    if action=="check":
        return preflight(rows,th)
    compare_hashes(RUN,read(RUN/"preflight.json"))
    a3b.verify(WORK,BASE)
    for v in "AWB":
        if action==v:
            return stage(rows,th,v)
        for k in range(5):
            stage_ok(v+str(k))
    if action=="seal":
        return policies(rows,th)
    check(action=="score","unknown action")
    compare_hashes(RUN,read(RUN/"seal.json"))
    from reporting import report
    report(rows,read(RUN/"policies.json"))


if __name__=="__main__":
    for command in sys.argv[1:]:
        main(command)
