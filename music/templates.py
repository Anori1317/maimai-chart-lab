"""M8: explicitly rank regular strings on an audio-derived peak map, then patch M3 locally."""
import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from corpus import FOLD, cases
from stack_study import peak_lists
from frame_study import sparse_counts
from groups import assess, assign, runs, summarize
from pairs import grid

LENGTHS = (3, 4, 5, 7, 9)
DIVS = (2, 3, 4, 6, 8, 12)


def peak_support(peaks, t, tol):
    """Maximum predicted confidence within tolerance of a template position."""
    j = np.searchsorted(peaks[:, 0], t)
    score = np.zeros_like(t)
    for idx in (np.clip(j-1, 0, len(peaks)-1), np.minimum(j, len(peaks)-1)):
        score = np.maximum(score, np.where(abs(peaks[idx, 0] - t) <= tol, peaks[idx, 1], 0.))
    return score


def proposals(peaks, beat, duration):
    """No reference notes or reference counts are used here."""
    meta, features = [], []
    for div in DIVS:
        d = beat/div
        if not .025-1e-8 <= d <= .200+1e-8:
            continue
        t = np.arange(0, duration, d)
        tol = min(.024, .45*d)
        v = peak_support(peaks, t, tol)
        half = peak_support(peaks, t + .5*d, min(.018, .26*d))
        for n in LENGTHS:
            all_scores = np.lib.stride_tricks.sliding_window_view(v, n)
            ix = np.flatnonzero((all_scores[:, 0] >= .28) & (all_scores[:, -1] >= .20) &
                                (all_scores.mean(1) >= .24))
            ix = ix[(ix > 0) & (ix+n < len(v))]
            if not len(ix):
                continue
            end = ix+n-1
            core = all_scores[ix]
            extra = np.lib.stride_tricks.sliding_window_view(half, n-1)[ix]
            values = [ix*0. + div, ix*0. + n, ix*0. + d, (ix % div) / div,
                      (end % div) / div, core.min(1), core.max(1), core.mean(1), core.std(1),
                      extra.max(1), extra.mean(1), half[ix-1], half[end]]
            for w in (core, core[:, ::-1]):
                values.extend([w[:, j] for j in range(3)])
            values.extend([core[:, ::2].mean(1), core[:, 1::2].mean(1)])
            for off in (1, 2, 3, 4, 6, 8, 12):
                values.extend([v[np.maximum(0, ix-off)], v[np.minimum(len(v)-1, end+off)]])
            for offset in (-2, -1, 1, 2):
                region = all_scores[np.clip(ix+offset*div, 0, len(all_scores)-1)]
                values.extend([region.mean(1), np.abs(region-core).mean(1)])
            meta.append(np.column_stack([t[ix], t[end], np.full(len(ix), n)]))
            features.append(np.column_stack(values))
    if not meta:
        return np.empty((0, 3)), np.empty((0, 43))
    return np.vstack(meta), np.vstack(features).astype("f")


def reference(meta, heads):
    target = np.zeros(len(meta), dtype=bool)
    for i, j in runs(heads):
        # Strict onset and end tolerances distinguish neighboring 32nd-note strings.
        target |= ((abs(meta[:, 0]-heads[i]) <= .012) & (abs(meta[:, 1]-heads[j]) <= .012)
                   & (meta[:, 2] == j-i+1))
    return target


def patch(original, meta, scores, cutoff):
    """Take non-conflicting high-scoring proposals. Keep exterior predictions unchanged."""
    chosen = []
    intervals = []
    spans = []
    for i in np.argsort(-scores, kind="stable"):
        if scores[i] < cutoff:
            break
        a, b, n = meta[i]
        d = (b-a)/(n-1)
        if any(a < right + 1.30*max(d, step) and b > left - 1.30*max(d, step)
               for left, right, step in spans):
            continue
        # Each boundary protects only the immediately adjacent subdivision.
        intervals.append((a-1.30*d, b+1.30*d))
        spans.append((a, b, d))
        chosen.append(i)
    if not chosen:
        return original.copy(), chosen
    keep = np.ones(len(original), dtype=bool)
    pieces = []
    for i, (lo, hi) in zip(chosen, intervals):
        keep &= (original <= lo) | (original >= hi)
        a, b, n = meta[i]
        pieces.append(np.linspace(a, b, int(n)))
    return np.sort(np.concatenate([original[keep], *pieces])), chosen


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
                    "sparse_fp", "sparse_hits", "proposed", "reachable", "chosen", "correct"])
        for k in range(5):
            lists = peak_lists(stack, k)
            features, labels, test = [], [], []
            for r in rows:
                sid = r["id"]
                p = lists[sid]
                meta, x = proposals(p, 4*grid(100, r["bpm"])[1], len(r["y"])/100)
                if FOLD[sid] == k:
                    test.append((r, p, meta, x))
                else:
                    features.append(x)
                    labels.append(reference(meta, r["times"]))
            model = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=23, min_samples_leaf=35,
                        learning_rate=.095, l2_regularization=2, early_stopping=False, random_state=47)
            model.fit(np.vstack(features), np.concatenate(labels))
            for r, peaks, meta, x in test:
                sid, slot = r["id"], r["slot"]
                t = r["times"]
                prob = model.predict_proba(x)[:, 1] if len(x) else np.empty(0)
                ref = refs[sid, slot]
                base = peaks[peaks[:, 1] >= float(ref["threshold"]), 0]
                if len(base) != int(ref["predicted"]) or assign(t, base)[1].sum() != int(ref["hits"]):
                    raise ValueError("M3 prediction mismatch")
                np.save(out / f"{sid}-{slot}.npy", np.c_[meta, prob])
                target = reference(meta, t)
                for name, cutoff in [("M3", 2.), ("strict", .45), ("wide", .18)]:
                    pred, chosen = patch(base, meta, prob, cutoff)
                    idx, hit = assign(t, pred)
                    w.writerow([name, sid, slot, k, hit.sum(), len(pred), len(t),
                                *assess(t, pred, idx), *sparse_counts(r, pred, hit),
                                len(meta), target.sum(), len(chosen), target[chosen].sum()])
            print("fold", k, flush=True)
    summarize(out, ("M3", "strict", "wide"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("cache", "stack", "frames", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(args.cache, args.stack, args.frames, args.out)
