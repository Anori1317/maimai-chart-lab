"""M7: can a second-stage model preserve fast runs and the space after them?

Train on out-of-fold peak lists only. The list of reference groups is for scoring.
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from corpus import FOLD, cases
from stack_study import peak_lists
from frame_study import sparse_counts
from pairs import grid


def runs(t):
    """Maximal 3-12 onset strings, nearly equal gaps, bounded on both sides."""
    gaps = np.diff(t)
    for i in range(1, len(gaps)-1):
        d = gaps[i]
        if not .025-1e-8 <= d <= .200+1e-8 or gaps[i-1] < 1.4*d-1e-8:
            continue
        j = i + 1
        while j < len(gaps) and abs(gaps[j]-d) <= .002:
            j += 1
        if j < len(gaps) and 3 <= j-i+1 <= 12 and gaps[j] >= 1.4*d-1e-8:
            yield i, j


def assign(t, pred):
    """M3 matching, retaining both directions of the assignment."""
    index = np.full(len(t), -1)
    j = 0
    for i, sec in enumerate(t):
        while j < len(pred) and pred[j] < sec - .025:
            j += 1
        if j < len(pred) and pred[j] <= sec + .025:
            index[i] = j
            j += 1
    hit = np.zeros(len(pred), bool)
    hit[index[index >= 0]] = True
    return index, hit


def assess(t, pred, index):
    """Order: count, start, end, complete, exact, clean gap, exact with gap."""
    stats = np.zeros(7, dtype=int)
    for i, j in runs(t):
        start = index[i] >= 0
        end = index[j] >= 0
        complete = (index[i:j+1] >= 0).all()
        exact = complete and index[j]-index[i] == j-i
        # Count only insertions strictly inside the gap, away from matching tolerances.
        left = np.searchsorted(pred, t[j]+.025, side="right")
        right = np.searchsorted(pred, t[j+1]-.025, side="left")
        clean = left >= right
        stats += [1, start, end, complete, exact, clean, exact and clean]
    return stats


def context(peaks, beat):
    """Look for pulse support, short strings, repetition and gaps in the *predicted* rhythm."""
    t, p = peaks.T
    idx = np.arange(len(p))
    quarter = t/beat
    out = [p]
    for div in (1, 2, 3, 4, 6, 8):
        out.append(abs(quarter*div - np.rint(quarter*div)))
    for offset in (-4, -3, -2, -1, 1, 2, 3, 4):
        j = np.clip(idx + offset, 0, len(t)-1)
        out.extend([p[j], (t[j]-t)/beat])
    # Alignment support at exact multiples of a hypothetical pulse on both sides.
    def support(want, tol):
        j = np.searchsorted(t, want)
        left = np.maximum(0, j-1)
        right = np.minimum(len(t)-1, j)
        return np.maximum(p[left]*np.clip(1-abs(t[left]-want)/tol, 0., 1.),
                          p[right]*np.clip(1-abs(t[right]-want)/tol, 0., 1.))

    for div in (2, 3, 4, 6, 8):
        d = beat/div
        tol = min(.028, d*.48)
        left, right = ([support(t+sign*d*k, tol) for k in range(1, 5)] for sign in (-1, 1))
        out.extend([left[0], right[0], np.minimum(left[0], right[0])])
        for side in (left, right):
            out.extend([np.minimum(side[0], side[1]), np.minimum.reduce(side[:3]),
                        side[2]-side[1], side[3]-side[2]])
    for n in (1, 2, 4, 8):
        out.extend([support(t-n*beat, .025), support(t+n*beat, .025)])
    for n in (1, 4, 8, 24):
        lo, hi = np.searchsorted(t, t-n*beat/2), np.searchsorted(t, t+n*beat/2)
        for val in (p, p**2, p >= .5, p >= .8):
            cs = np.r_[0., np.cumsum(val)]
            out.append((cs[hi]-cs[lo])/n)
    return np.column_stack(out).astype("f")


def local_target(t, times):
    # Avoid teaching the model to prefer an early, weak peak over a closer one.
    j = np.searchsorted(t, times)
    left = np.clip(j-1, 0, len(t)-1)
    right = np.minimum(j, len(t)-1)
    nearest = np.where(abs(t[left]-times) <= abs(t[right]-times), left, right)
    labels = np.zeros(len(t), dtype=bool)
    labels[nearest[abs(t[nearest]-times) <= .025]] = True
    return labels


def keep(peaks, prob, n):
    return peaks[np.sort(np.argsort(-prob, kind="stable")[:n]), 0]


def run(cache, stack, frames, out):
    rows = cases(cache)
    with (frames / "frames.csv").open(encoding="utf-8-sig") as f:
        refs = {(r["id"], int(r["slot"])): r for r in csv.DictReader(f)
                if r["input"] == "augmented"}
    for r in rows:
        r["times"] = np.asarray(r["times"])
        r["y"] = range(len(np.load(cache / (r["id"] + "-base.npy"), mmap_mode="r")))
    out.mkdir(exist_ok=True, parents=True)
    with (out / "groups.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "id", "slot", "fold", "hits", "predicted", "total", "groups",
                    "start", "end", "complete", "exact", "clean", "exact_clean",
                    "sparse_fp", "sparse_hits"])
        for k in range(5):
            lists = peak_lists(stack, k)
            features, labels, test = [], [], []
            for r in rows:
                sid = r["id"]
                p = lists[sid]
                x = context(p, 4*grid(100, r["bpm"])[1])
                if FOLD[sid] == k:
                    test.append((r, p, x))
                else:
                    features.append(x)
                    labels.append(local_target(p[:, 0], r["times"]))
            model = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=23, min_samples_leaf=65,
                        learning_rate=.095, l2_regularization=2, early_stopping=False, random_state=47)
            model.fit(np.vstack(features), np.concatenate(labels))
            for r, peaks, x in test:
                sid, slot = r["id"], r["slot"]
                t = r["times"]
                prob = model.predict_proba(x)[:, 1]
                ref = refs[sid, slot]
                base = peaks[peaks[:, 1] >= float(ref["threshold"]), 0]
                if len(base) != int(ref["predicted"]) or assign(t, base)[1].sum() != int(ref["hits"]):
                    raise ValueError("M3 prediction mismatch")
                np.save(out / f"{sid}-{slot}.npy", np.c_[peaks, prob])
                for name, pred in [("M3", base), ("fixed", keep(peaks, prob, len(base))),
                                   ("free", peaks[prob >= .40, 0])]:
                    idx, hit = assign(t, pred)
                    w.writerow([name, sid, slot, k, hit.sum(), len(pred), len(t),
                                *assess(t, pred, idx), *sparse_counts(r, pred, hit)])
    summarize(out)


def summarize(out, names=("M3", "fixed", "free")):
    with (out / "groups.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    print(rows[0][4:])
    for name in names:
        v = np.asarray([r[4:] for r in rows[1:] if r[0] == name], dtype=int).sum(0)
        print(name, v.tolist(), "F1", 2*v[0]/(v[1]+v[2]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("cache", "stack", "frames", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(args.cache, args.stack, args.frames, args.out)
