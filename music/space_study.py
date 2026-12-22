"""M4: downrank candidate peaks in predicted sparse windows at fixed per-song count."""
import argparse
import csv
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d
from sklearn.ensemble import ExtraTreesRegressor

from corpus import cases, FOLD
from frame_study import match, sparse_counts
from pairs import grid


def windows(a, step):
    # Only the first 16 columns of M3 (audio flux and energy); no chart inputs.
    n = int(len(a)/100/step)
    edges = np.rint(np.arange(n+1) * 100 * step).astype(int)
    x = np.stack([np.r_[v.mean(0), v.std(0), np.quantile(v, .9, axis=0)]
                  for v in np.split(a[:edges[-1], :16], edges[1:-1])])
    z = (x - x.mean(0)) / (x.std(0) + 1e-6)
    return np.c_[x, z, z - uniform_filter1d(z, 5, axis=0),
                 uniform_filter1d(z, 3, axis=0), np.arange(n)/n, np.full(n, step)]


def rerank(peaks, threshold, step, sparse):
    # No target count from the chart. Spend exactly the original detector's budget.
    count = int((peaks[:, 1] >= threshold).sum())
    idx = np.searchsorted(np.arange(len(sparse)+1)*step, peaks[:, 0]+1e-6, side="right")-1
    penalty = np.r_[sparse, 0.][np.minimum(idx, len(sparse))]
    score = peaks[:, 1] - .20 * penalty
    keep = np.argsort(-score, kind="stable")[:count]
    return peaks[np.sort(keep), 0]


def main(cache, frames, target):
    rows = cases(cache)
    with (frames / "frames.csv").open(encoding="utf-8-sig") as f:
        baseline = {(r["id"], int(r["slot"])): r for r in csv.DictReader(f)
                    if r["input"] == "augmented"}
    for r in rows:
        key = r["id"]
        a = np.load(frames / f"{key}-frames.npy", mmap_mode="r")
        r["y"] = range(len(a))
        step = 32 * grid(len(a), r["bpm"])[1]
        r["x"] = windows(a, step)
        r["step"] = step
        r["times"] = np.array(r["times"])
        edges = np.arange(len(r["x"])+1)*step
        counts = np.diff(np.searchsorted(r["times"], edges-1e-6))
        r["sparse"] = (counts/step <= 2).astype(float)
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["input", "id", "slot", "fold", "hits", "predicted", "total", "sparse_fp",
                    "sparse_hits", "moved"])
        for k in range(5):
            train = [r for r in rows if FOLD[r["id"]] not in {k, (k+1) % 5}]
            model = ExtraTreesRegressor(n_estimators=90, min_samples_leaf=5,
                                        max_features=.5, n_jobs=3, random_state=712)
            model.fit(np.vstack([r["x"] for r in train]), np.concatenate([r["sparse"] for r in train]))
            for r in rows:
                key, slot = r["id"], r["slot"]
                if FOLD[key] != k:
                    continue
                base = baseline[key, slot]
                peaks = np.load(frames / f"augmented-{key}-{slot}.npy")
                th = float(base["threshold"])
                old = peaks[peaks[:, 1] >= th, 0]
                pred = rerank(peaks, th, r["step"], model.predict(r["x"]))
                if len(pred) != int(base["predicted"]) or int(base["fold"]) != k:
                    raise ValueError("wrong baseline")
                hit = match(r["times"], pred)
                w.writerow(["rerank", key, slot, k, hit.sum(), len(pred), len(r["times"]),
                            *sparse_counts(r, pred, hit), len(np.setdiff1d(old, pred))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("frames", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    main(args.cache, args.frames, args.target)
