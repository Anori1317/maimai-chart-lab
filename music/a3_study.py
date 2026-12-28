"""A3-1: freeze alternatives, audit reachability, then fit once per outer fold."""
import argparse
import itertools
import json
from pathlib import Path
import platform
import subprocess

import numpy as np
import sklearn
from sklearn.ensemble import ExtraTreesClassifier

from a3_gap import propose, oracle, preference, confidence, merge, group_scores
from audit_onsets import read_table, save
from corpus import cases, FOLD, FOLDS, digest
from frame_study import sparse_counts, training_mask, train_detector, peaks
from groups import assign, assess

HERE = Path(__file__).resolve().parent
CUTS = [.50, .55, .60, .65, .70, .75, .80, .85, .90, .95, 1.01]
SEED = 3101


def dump(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)


def inputs(work):
    rows = cases(work/"features")
    keys = {(r["id"], r["slot"]) for r in rows}
    frame = read_table(work/"frames/frames.csv", "input", "augmented", keys)
    m7 = read_table(work/"groups/groups.csv", "model", "M3", keys)
    th = {}
    for r in rows:
        sid, slot = key = r["id"], r["slot"]
        r["tag"] = f"{sid}-{slot}"
        r["path"] = work/f"frames/{sid}-frames.npy"
        r["times"] = np.asarray(r["times"])
        r["y"] = range(len(np.load(r["path"], mmap_mode="r")))
        k = FOLD[sid]
        val = float(frame[key]["threshold"])
        if int(frame[key]["fold"]) != k or th.setdefault(k, val) != val:
            raise ValueError("inconsistent fold or M3 threshold")
        r["m7"] = m7[key]
    return rows, th


def outer(rows, k):
    v = (k+1) % 5
    return tuple([r for r in rows if FOLD[r["id"]] in ids]
                 for ids in (set(range(5))-{k, v}, {v}, {k}))


def freeze(work, out, rows, th):
    out.mkdir(parents=True, exist_ok=False)
    paths = [work/s for s in ("features/cases.json", "groups/groups.csv", "frames/frames.csv")]
    paths.extend(work/f"frames/augmented-{r['tag']}.npy" for r in rows)
    paths.extend(work/f"frames/{sid}-frames.npy" for sid in FOLD)
    paths.extend(work/"stack"/archive(k) for k in range(5))
    version = subprocess.check_output(["git", "-c", "safe.directory="+HERE.parent.as_posix(),
                 "-C", str(HERE.parent), "rev-parse", "HEAD"], text=True).strip()
    dump(out/"manifest.json", dict(head=version, python=platform.python_version(),
         sklearn=sklearn.__version__, numpy=np.__version__, folds=FOLDS, thresholds=th,
         validation="(test+1)%5", inner="exclude test, validation and own",
         seeds=dict(bootstrap=704, ranker=SEED, detector=47, mask="song ID"),
         bootstrap=5000, cuts=CUTS, main="equal-song exact+clean fraction",
         accept="fixed>broken, lower CI>0, F1>=M3, no damaged pauses",
         inputs={p.relative_to(work).as_posix():digest(p) for p in paths},
         code={p.name:digest(p) for p in HERE.glob("*.py")}))
    for k in range(5):
        with np.load(work/"stack"/archive(k)) as cached:
            for r in outer(rows, k)[2]:
                p = np.load(work/f"frames/augmented-{r['tag']}.npy")
                np.testing.assert_array_equal(p, cached[r["id"]])
                base, win, x = propose(p, th[k], r["bpm"])
                np.savez(out/(r["tag"]+".npz"), base=base, windows=win, x=x)
        print("frozen", k, flush=True)


def archive(k):
    a, b = sorted((k, (k+1) % 5))
    return f"exclude-{a}-{b}.npz"


def frozen(out, r):
    with np.load(out/(r["tag"]+".npz")) as f:
        return f["base"], f["windows"], f["x"]


def upper_bound(out, rows):
    table = []
    for k in range(5):
        for r in outer(rows, k)[2]:
            b, win, _ = frozen(out, r)
            t = r["times"]
            idx, hit = assign(t, b)
            old = assess(t, b, idx)
            g = r["m7"]
            stats = [FOLD[r["id"]], int(hit.sum()),len(b),len(t),*old,*sparse_counts(r,b,hit)]
            keys = "fold hits predicted total groups start end complete exact clean exact_clean sparse_fp sparse_hits"
            if stats != [int(g[q]) for q in keys.split()]:
                raise ValueError("M3/M7 regression: "+r["tag"])
            add, reachable = oracle(t, b, win[:, 2])
            pred = merge(b, add)
            new = assess(t, pred, assign(t, pred)[0])
            np.savez(out/(r["tag"]+"-oracle.npz"), add=add, reachable=sorted(reachable))
            table.append(dict(chart=r["tag"], fold=k, candidates=len(win), groups=int(old[0]),
                              baseline=int(old[-1]), best=int(new[-1]), reachable=len(reachable)))
        print("checked fold", k, flush=True)
    save(out/"oracle.csv", table)
    sums = {q:sum(r[q] for r in table) for q in ("candidates","groups","baseline","best","reachable")}
    if (sums["groups"], sums["baseline"]) != (2422,323):
        raise ValueError("A1 mismatch")
    print(sums)
    dump(out/"gate.json", sums)


def inner_cache(rows, out, k):
    """Only for ranker training inputs. Reuse a detector for identical training pairs."""
    train, _, _ = outer(rows, k)
    for i in sorted({FOLD[r["id"]] for r in train}):
        fit = [r for r in train if FOLD[r["id"]] != i]
        ids = sorted({FOLD[r["id"]] for r in fit})
        assert len(ids)==2 and not set(ids) & {i, k, (k+1)%5}
        path = out/f"fit-{ids[0]}-{ids[1]}.npz"
        if not path.exists():
            data = []
            for r in fit:
                y, mask = training_mask(r["times"], len(r["y"]), r["id"])
                data.append(dict(path=r["path"], y=y, mask=mask))
            detector = train_detector(data)
            # Only compute predictions needed by some outer training split.
            needed = {j for j in range(5) if j not in ids and any(
                set(range(5))-{a,(a+1)%5,j} == set(ids) for a in range(5))}
            files = {r["id"]:r["path"] for r in rows if FOLD[r["id"]] in needed}
            np.savez(path, **{s:peaks(detector,f) for s,f in files.items()})
            print("cached inner", ids, flush=True)
        with np.load(path) as p:
            for r in train:
                if FOLD[r["id"]] == i:
                    yield r, p[r["id"]]


def fit_ranker(rows, out, k, threshold):
    examples, targets, names = [], [], []
    for r, p in inner_cache(rows, out, k):
        b, win, x = propose(p, threshold, r["bpm"])
        examples.append(x)
        targets.append(preference(r["times"], b, win[:,2]))
        names.extend([r["id"]]*len(win))
    x, y = np.vstack(examples), np.concatenate(targets)
    ids, inverse, counts = np.unique(names, return_inverse=True, return_counts=True)
    assert set(ids) == {r["id"] for r in outer(rows,k)[0]}
    weights = 1./counts[inverse]
    model = ExtraTreesClassifier(n_estimators=160, min_samples_leaf=8, max_features=.4,
                                n_jobs=1, random_state=SEED)
    model.fit(np.vstack([x,-x]), np.r_[y,~y], sample_weight=np.tile(weights,2))
    return model, dict(pairs=len(y), positive=int(y.sum()))


def validation(rows, model, cached, th):
    vals = []
    for r in rows:
        b, win, x = propose(cached[r["id"]], th, r["bpm"])
        vals.append((r["id"], r["times"], b, win[:,2], confidence(model,x)))
    table = []
    for cut in CUTS:
        group = {}
        hits = total = predicted = gaps = 0
        for sid,t,b,opts,prob in vals:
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
    # The last choice is a true abstention. Ties prefer fewer gap errors, then higher cut.
    best = max((z for z in table if z["f1"] >= table[-1]["f1"]),
               key=lambda z:(z["macro"], -z["gap_extra"], z["cut"]))
    return best["cut"], table


def fit_one(work, out, rows, th, k):
    gate = json.loads((out/"gate.json").read_bytes())
    if gate["best"] <= gate["baseline"]:
        raise ValueError("No room for improvement. Do not fit.")
    meta = json.loads((out/"manifest.json").read_bytes())
    if any(digest(HERE/p)!=h for p,h in meta["code"].items()):
        raise ValueError("code changed since freeze")
    train, val, test = outer(rows,k)
    model, sizes = fit_ranker(rows, out, k, th[k])
    with np.load(work/"stack"/archive(k)) as cached:
        cut, table = validation(val, model, cached, th[k])
    dump(out/f"policy-{k}.json",dict(test=k, validation=(k+1)%5,
         training=sorted({FOLD[r["id"]] for r in train}), **sizes, cut=cut, grid=table))
    for r in test:
        b, win, x = frozen(out,r)
        prob = confidence(model,x)
        assert np.allclose(prob+confidence(model,-x),1)
        np.savez(out/(r["tag"]+"-prediction.npz"), prob=prob, add=win[prob>cut,2])
    print("locked", k, sizes, cut, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("stage", choices=["freeze","oracle","pilot","rest"])
    args = parser.parse_args()
    data, thresholds = inputs(args.work)
    if args.stage == "freeze":
        freeze(args.work,args.out,data,thresholds)
    elif args.stage == "oracle":
        upper_bound(args.out,data)
    else:
        for fold in ([0] if args.stage == "pilot" else range(1,5)):
            fit_one(args.work,args.out,data,thresholds,fold)
