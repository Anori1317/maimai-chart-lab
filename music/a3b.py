"""A3-1B: reproduce the frozen A3-1 ranker, then change just one column."""
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from a3_gap import confidence, group_scores, merge, preference, propose
from a3_study import (CUTS, HERE, SEED, archive, dump, freeze, frozen, inner_cache,
                      inputs, outer)
from audit_onsets import save
from corpus import FOLD, FOLDS, digest
from groups import assign
from pairs import stems_features, dsh_features

STEMS = ("drums", "bass", "other", "vocals")


def read(path):
    return json.loads(path.read_bytes())


def check(ok, message):
    if not ok:
        raise ValueError(message)


def frames_at(seconds, length):
    frames = np.rint(seconds * 100).astype(int)
    check(np.all((frames >= 0) & (frames < length))
          and np.allclose(frames/100, seconds, rtol=0, atol=1e-9), "off M3 grid")
    return frames


def support(base, seconds, stems):
    """Return immediate anchors and n x 3 x 4 within-track empirical percentiles."""
    j = base.searchsorted(seconds)
    check(np.all((0 < j) & (j < len(base))) and np.all(base[j] > seconds),
          "not a strict internal gap")
    times = np.column_stack((base[j-1], seconds, base[j]))
    flux = stems[:, :, 4]
    ticks = frames_at(times, len(flux))
    loc = np.clip(ticks[..., None] + [-1, 0, 1], 0, len(flux)-1)
    maxima = flux[loc].max(axis=2)
    values = np.empty_like(maxima, dtype=np.float64)
    for s in range(4):
        values[..., s] = np.searchsorted(np.sort(flux[:, s]), maxima[..., s],
                                         side="right") / len(flux)
    values[maxima == 0] = 0
    return times, values


def augment(x, base, win, stem):
    if stem is None:
        return x
    _, points = support(base, win[:, 2], stem)
    return np.column_stack((x, points.min(axis=1).max(axis=1)))


def compare_hashes(root, hashes):
    for name, h in hashes.items():
        check(digest(root/name) == h, f"changed file {name}")


def preflight(work, run, rows, th):
    old = work/"a3-1"
    prior = read(old/"manifest.json")
    compare_hashes(HERE, prior["code"])
    freeze(work, run, rows, th)
    current = read(run/"manifest.json")
    for key in ("folds", "thresholds", "cuts", "seeds", "bootstrap", "inputs",
                "sklearn", "numpy", "python"):
        check(current[key] == prior[key], "A3-1 mismatch: "+key)
    paths = [old/"manifest.json"]
    audit, folds = [], []
    for k in range(5):
        train, val, test = outer(rows, k)
        v = (k+1) % 5
        sets = [{r["id"] for r in part} for part in (train, val, test)]
        check(sets[2] == set(FOLDS[k]) and sets[1] == set(FOLDS[v])
              and sets[0] == set(FOLD)-sets[1]-sets[2], "outer split")
        with np.load(work/"stack"/archive(k)) as p:
            check(set(p.files) == sets[1] | sets[2], "wrong validation/test cache")
        for i in sorted({FOLD[s] for s in sets[0]}):
            a, b = sorted(set(range(5)) - {i, v, k})
            path = old/f"fit-{a}-{b}.npz"
            with np.load(path) as p:
                check(set(FOLDS[i]) <= set(p.files)
                      and not set(p.files).intersection(FOLDS[a]+FOLDS[b]), "inner split")
            folds.append(dict(test=k, validation=v, ranker_train=sorted({i,a,b}),
                              held_out_for_training_features=i, detector_train=[a,b]))
            paths.append(path)
        paths.append(old/f"policy-{k}.json")
        for r in test:
            sid, tag = r["id"], r["tag"]
            base, win, x = frozen(run, r)
            for new, ref in zip((base, win, x), frozen(old,r)):
                np.testing.assert_array_equal(new, ref)
            paths.extend([old/f"{tag}.npz", old/f"{tag}-prediction.npz",run/f"{tag}.npz"])
            n = len(r["y"])
            for kind in ("stems", "dsh", "base"):
                paths.append(work/f"features/{sid}-{kind}.npy")
            s = np.load(work/f"features/{sid}-stems.npy")
            d = np.load(work/f"features/{sid}-dsh.npy")
            check(s.shape==(n,4,7) and np.isfinite(s).all() and (s[:,:,4]>=0).all()
                  and len(np.load(work/f"features/{sid}-base.npy",mmap_mode="r")) == n,
                  "bad frame count or flux: "+sid)
            timeline = np.arange(n)/100
            suffix = np.c_[stems_features(s,timeline),dsh_features(d,timeline)].astype("f")
            np.testing.assert_array_equal(np.load(r["path"],mmap_mode="r")[:,-suffix.shape[1]:],
                                          suffix)
            peaks = np.load(work/f"frames/augmented-{tag}.npy")
            frames_at(peaks[:,0], n)
            np.testing.assert_array_equal(base, peaks[peaks[:,1] >= th[k],0])
            audit.append(dict(id=sid, slot=r["slot"], fold=k, frames=n, peaks=len(peaks),
                              threshold=th[k], base=len(base), windows=len(win),
                              feature_columns=x.shape[1], identical=True))
    check(sum(r["windows"] for r in audit)==8882 and sum(r["base"] for r in audit)==34703,
          "candidate count changed")
    save(run/"reproduction.csv",audit)
    dump(run/"protocol.json",dict(splits=folds, column="max_stem(min_three(ECDF(max_flux_pm10ms)))",
         percentile="right CDF, zero forced to 0", cut="strictly greater",
         ranking="descending midrank within chart, AP over pooled outer options; not a gate",
         extra_hashes={p.relative_to(work).as_posix():digest(p) for p in sorted(set(paths))}))
    print("preflight ok: 34 songs, 38 charts, 8882 frozen candidates")


def train_data(rows, old, k, threshold, stems):
    examples, labels, names = [], [], []
    for r,p in inner_cache(rows, old, k):
        sid = r["id"]
        check(FOLD[sid] not in (k,(k+1)%5), "leakage into training")
        b, w, x = propose(p, threshold, r["bpm"])
        examples.append(augment(x,b,w,stems.get(sid)))
        labels.append(preference(r["times"],b,w[:,2]))
        names.extend([sid]*len(w))
    x, y = np.vstack(examples), np.concatenate(labels)
    ids, inverse, counts = np.unique(names,return_inverse=True,return_counts=True)
    check(set(ids) == {r["id"] for r in outer(rows,k)[0]}, "missing training song")
    return x, y, 1./counts[inverse]


def choose_cut(val):
    table = []
    for cut in CUTS:
        group = {}
        hits = total = predicted = gaps = 0
        for sid,t,b,opts,prob in val:
            pred = merge(b, opts[prob > cut])
            idx, hit = assign(t,pred)
            hits += int(hit.sum())
            total += len(t)
            predicted += len(pred)
            scores = group_scores(t,pred,idx)
            group.setdefault(sid,[]).extend(int(z[2]) for z in scores)
            gaps += sum(z[3] for z in scores)
        table.append(dict(cut=cut, macro=float(np.mean([np.mean(a) for a in group.values() if a])),
                          f1=2*hits/(total+predicted), gap_extra=gaps, added_total=predicted))
    best = max((z for z in table if z["f1"] >= table[-1]["f1"]),
               key=lambda z:(z["macro"], -z["gap_extra"], z["cut"]))
    return best["cut"], table


def fit(work, run, rows, th, k, baseline):
    old = work/"a3-1"
    target = run/"replay" if baseline else run
    target.mkdir(exist_ok=True)
    train, val, test = outer(rows,k)
    stems = {} if baseline else {s:np.load(work/f"features/{s}-stems.npy") for s in FOLD}
    x,y,weights = train_data(rows,old,k,th[k],stems)
    if baseline:
        np.savez(target/f"train-{k}.npz",x=x,y=y,weights=weights)
    else:
        with np.load(run/f"replay/train-{k}.npz") as ref:
            np.testing.assert_array_equal(x[:,:-1],ref["x"])
            np.testing.assert_array_equal(y,ref["y"])
            np.testing.assert_array_equal(weights,ref["weights"])
        check(x.shape[1]==47 and np.isfinite(x).all(), "bad training features")
        dump(run/f"train-support-{k}.json",
             {label:np.quantile(x[y==flag,-1],[0,.25,.5,.75,1]).tolist()
              for label,flag in (("positive",True),("negative",False))})
    model = ExtraTreesClassifier(n_estimators=160,min_samples_leaf=8,max_features=.4,
                                 n_jobs=1,random_state=SEED)
    model.fit(np.vstack([x,-x]),np.r_[y,~y],sample_weight=np.tile(weights,2))
    vals = []
    with np.load(work/"stack"/archive(k)) as cache:
        for r in val:
            sid = r["id"]
            b, w, z = propose(cache[sid],th[k],r["bpm"])
            vals.append((sid,r["times"],b,w[:,2],confidence(model,augment(z,b,w,stems.get(sid)))))
    cut,grid = choose_cut(vals)
    policy = dict(test=k, validation=(k+1)%5, training=sorted({FOLD[r["id"]] for r in train}),
                  pairs=len(y),positive=int(y.sum()),cut=cut,grid=grid)
    if baseline:
        check(policy == read(old/f"policy-{k}.json"), "validation replay mismatch")
    dump(target/f"policy-{k}.json",policy)
    # No test outcomes until the five policies have been locked.
    for r in test:
        b,w,z = frozen(run,r)
        z = augment(z,b,w,stems.get(r["id"]))
        prob = confidence(model,z)
        np.testing.assert_allclose(prob+confidence(model,-z),1)
        add = w[prob>cut,2]
        name = r["tag"]+"-prediction.npz"
        if baseline:
            with np.load(old/name) as prior:
                np.testing.assert_array_equal(prob,prior["prob"])
                np.testing.assert_array_equal(add,prior["add"])
        np.savez(target/name,prob=prob,add=add)
    dump(target/f"lock-{k}.json",{p.name:digest(p) for p in
         [target/f"policy-{k}.json"]+[target/(r["tag"]+"-prediction.npz") for r in test]})
    print("locked", "A3-1 replay" if baseline else "A3-1B",k,len(y),int(y.sum()),cut,flush=True)


def verify(work,run):
    manifest = read(run/"manifest.json")
    compare_hashes(HERE, manifest["code"])
    compare_hashes(work,manifest["inputs"])
    compare_hashes(work,read(run/"protocol.json")["extra_hashes"])


def main(work,run,stage):
    rows,th = inputs(work)
    if stage=="verify":
        return preflight(work,run,rows,th)
    verify(work,run)
    baseline = stage.startswith("replay")
    if not baseline:
        for k in range(5):
            compare_hashes(run/"replay",read(run/f"replay/lock-{k}.json"))
    pilot = stage.endswith("pilot")
    if not pilot:
        target = run/"replay" if baseline else run
        compare_hashes(target,read(target/"lock-0.json"))
    for k in ([0] if pilot else range(1,5)):
        fit(work,run,rows,th,k,baseline)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("work",type=Path)
    cli.add_argument("run",type=Path)
    cli.add_argument("stage",choices=["verify","replay-pilot","replay-rest","pilot","rest"])
    args = cli.parse_args()
    main(**vars(args))
