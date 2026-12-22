"""M6. Cross-fit a noisy rhythm for training. Neither the outer nor the target fold
contributes labels to the first-stage model for that row. No threshold tuning."""
import argparse
from itertools import combinations
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from corpus import cases, FOLD
from evaluate import folds, report
from frame_study import training_mask, train_detector, peaks
from pairs import dataset, grid
from phrase_study import contrast


def split(rows, a, b):
    if a == b:
        raise ValueError("need two distinct held-out folds")
    tr = [r for r in rows if FOLD[r["id"]] not in {a, b}]
    te = [r for r in rows if FOLD[r["id"]] in {a, b}]
    return tr, te


def peak_lists(folder, outer):
    """Assemble a full dataset without using outer or own labels for any peak list."""
    lists = {}
    for i in range(5):
        if i == outer:
            continue
        a, b = sorted([outer, i])
        with np.load(folder / f"exclude-{a}-{b}.npz") as data:
            if set(data.files) != {song for song in FOLD if FOLD[song] in (a, b)}:
                raise ValueError("wrong cross-fit archive")
            for song in data.files:
                if FOLD[song] == i or (FOLD[song] == outer and i == (outer+1) % 5):
                    lists[song] = data[song]
    return lists


def crossfit(cache, frames, folder):
    folder.mkdir(exist_ok=True, parents=True)
    rows = cases(cache)
    for r in rows:
        key = r["id"]
        r["path"] = frames / f"{key}-frames.npy"
        n = len(np.load(r["path"], mmap_mode="r"))
        r["y"], r["mask"] = training_mask(np.array(r["times"]), n, key)

    for a, b in combinations(range(5), 2):
        path = folder / f"exclude-{a}-{b}.npz"
        train, test = split(rows, a, b)
        model = train_detector(train)
        scores = {}
        for r in test:
            if r["id"] in scores:
                continue
            scores[r["id"]] = peaks(model, r["path"])
        np.savez(path, **scores)
        print("excluded", a, b, flush=True)


def estimated(meta, beat, folder):
    # For pair in fold i, each prediction is made without i and one more fold.
    # Generate one training context for every possible outer evaluation fold.
    est = {}
    for a, b in combinations(range(5), 2):
        with np.load(folder / f"exclude-{a}-{b}.npz") as scores:
            for s in scores.files:
                if FOLD[s] not in (a, b):
                    raise ValueError("unexpected prediction")
                est[s, b if FOLD[s] == a else a] = scores[s]
    features = []
    for song, slot, i, j, _, _ in meta:
        k = FOLD[song]
        d = beat[song]
        ta, tb = i*d/4, j*d/4
        vectors = []
        for outer in range(5):
            # For the final outer test reuse the three-train-fold M3 partition.
            exclude = outer if k != outer else (k+1) % 5
            p = est[song, exclude]

            def confidence(t):
                return p[abs(p[:, 0]-t) <= .025, 1].max(initial=0.)

            v = contrast(p[p[:, 1] >= .5, 0], ta, tb, d)
            vectors.append(np.r_[confidence(ta)-confidence(tb), v])
        features.append(vectors)
    return np.stack(features)


def score(meta, z, ctx):
    songs = np.array([r[0] for r in meta])
    outputs = {k: np.zeros(len(meta)) for k in ("base", "confidence", "rhythm", "both")}
    for k, (tr, te) in enumerate(folds(songs)):
        for name, cols in (("base", slice(0, 0)), ("confidence", slice(0, 1)),
                           ("rhythm", slice(1, None)), ("both", slice(None))):
            x = np.c_[z, ctx[:, k, cols]]
            model = ExtraTreesClassifier(n_estimators=150, max_features=.35, min_samples_leaf=6,
                                         n_jobs=3, random_state=452)
            model.fit(np.vstack([x[tr], -x[tr]]), np.repeat([1, 0], tr.sum()))
            y = model.predict_proba(x[te])[:, 1] - model.predict_proba(-x[te])[:, 1]
            outputs[name][te] = .5 + .5*np.sign(y)
    return outputs


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("frames", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    crossfit(args.cache, args.frames, args.out)
    kinds = ["phase", "stems", "dsh", "muq"]
    meta, parts = dataset(args.cache, kinds)
    z = np.column_stack([parts[k] for k in ["base", *kinds]])
    beat = {r["id"]: grid(100, r["bpm"])[1]*4 for r in cases(args.cache)}
    ctx = estimated(meta, beat, args.out)
    report(args.out, meta, score(meta, z, ctx))
