"""Exploratory full-grid selection. Never uses pair membership or chart spans at inference."""
import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from corpus import cases, FOLD
from pairs import features, labels, match
from evaluate import compare


def grid_hits(t, heads):
    # Grid spacing exceeds 50 ms, so every reference can match at most one grid cell.
    if (np.diff(t) <= .05).any():
        raise ValueError("requires grid spacing above 50 ms")
    j = np.searchsorted(heads, t)
    return np.minimum(abs(heads[np.maximum(j-1, 0)] - t),
                      abs(heads[np.minimum(j, len(heads)-1)] - t)) <= .025


def sparse_cells(t, heads):
    step = 32 * t[1]
    windows = np.arange(len(t)) // 32
    n = np.diff(np.searchsorted(heads, np.arange(windows[-1]+2) * step - 1e-6))
    complete = (windows + 1) * 32 <= len(t)
    return complete & (n[windows] / step <= 2)


def corpus(cache):
    data = []
    previous = None
    for r in cases(cache):
        if r["id"] != previous:
            t, x = features(cache, r, ["muq", "phase", "dsh", "stems"])
            a = np.column_stack([x[k] for k in ("base", "phase", "stems", "dsh", "muq")])
            previous = r["id"]
        ref = np.array(r["times"])
        pairs = list(match(t, a[:, 0], *labels(r, t, a[:, 0])))
        data.append(dict(id=previous, slot=r["slot"], fold=FOLD[previous], t=t, x=a,
                         y=grid_hits(t, ref), sparse=sparse_cells(t, ref), total=len(ref),
                         pairs=pairs))
    return data


def choose(val):
    y = np.concatenate([r["y"] for r in val])
    scores = np.concatenate([r["p"] for r in val])
    total = sum(r["total"] for r in val)

    def f1(th):
        pred = scores >= th
        return 2 * (pred & y).sum() / (pred.sum() + total)

    return max(np.arange(10, 91) / 100, key=f1)


def fit(data, width):
    for k in range(5):
        val = [r for r in data if r["fold"] == (k+1) % 5]
        test = [r for r in data if r["fold"] == k]
        train = [r for r in data if r["fold"] not in (k, (k+1) % 5)]
        model = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=23,
                    min_samples_leaf=65, learning_rate=.095, l2_regularization=2,
                    early_stopping=False, random_state=47)
        model.fit(np.vstack([r["x"][:, :width] for r in train]),
                  np.concatenate([r["y"] for r in train]))
        for r in val + test:
            r["p"] = model.predict_proba(r["x"][:, :width])[:, 1]
        th = choose(val)
        for r in test:
            r["heldout"] = r["p"].copy()
            r["th"] = th


def evaluate(data, name, out, writer):
    counts = []
    scores = []
    for r in data:
        p = r["heldout"]
        pred = p >= r["th"]
        y, s = r["y"], r["sparse"]
        vals = [(pred & y).sum(), pred.sum(), r["total"], y.sum(), s.sum(),
                (s & pred & ~y).sum(), (s & pred & y).sum(), (s & y).sum()]
        counts.append(vals)
        scores.extend(.5 + .5 * np.sign(p[i] - p[j]) for i, j in r["pairs"])
        writer.writerow([name, r["id"], r["slot"], r["fold"], r["th"], *vals])
        np.save(out / f"{name}-{r['id']}-{r['slot']}.npy", p)
    hits, n, total, available, sparse, fp, tp, pos = np.sum(counts, axis=0)
    print(name, "F1", round(2*hits/(n+total), 6), hits, n, total, "reachable", available,
          "sparse", sparse, fp, tp, pos, "paired", np.mean(scores), flush=True)
    return np.array(scores)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    data = corpus(args.cache)
    songs = np.array([r["id"] for r in data for _ in r["pairs"]])
    if len(songs) != 1819:
        raise ValueError("pair mismatch")
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "grid.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["input", "id", "slot", "fold", "threshold", "hits", "predicted",
                         "total", "reachable", "sparse_cells", "sparse_fp", "sparse_hits",
                         "sparse_reachable"])
        for name, width in [("grid_base", 124), ("grid_full", None)]:
            fit(data, width)
            scores = evaluate(data, name, args.out, writer)
            if width is not None:
                baseline = scores
            else:
                print(compare(songs, baseline, scores))


if __name__ == "__main__":
    main()
