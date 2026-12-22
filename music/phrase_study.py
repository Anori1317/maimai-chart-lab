"""M5: diagnose the value of a surrounding rhythm, keeping chart and audio inputs distinct."""
import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from corpus import cases
from evaluate import folds, report
from pairs import dataset, grid


def option(context, t, beat):
    # Distances in units of a folded sixteenth. No key, object type, slot or span.
    offsets = (context-t) * (4/beat)
    left = -offsets[offsets < 0][::-1]
    right = offsets[offsets > 0]
    out = []
    for side in (left, right):
        near = np.minimum(np.pad(side[:4], (0, max(0, 4-len(side))), constant_values=32.), 32.)
        gaps = np.diff(np.r_[0., near])
        out.extend(near)
        out.extend(gaps)
        out.extend(abs(np.diff(gaps)))
        for lag in (.5, 1., 1.5, 2., 3., 4., 6., 8., 12., 16.):
            out.append(np.min(abs(side-lag), initial=1.))
        out.extend(int((side <= radius+.05).sum()) for radius in (2, 4, 8, 16))
    # How well does the candidate complete a symmetric or repeating group?
    a = min(32., left[0]) if len(left) else 32.
    b = min(32., right[0]) if len(right) else 32.
    out.extend([min(a,b), max(a,b), abs(a-b), min(a,b)/max(a,b), a+b])
    return np.asarray(out).round(4)


def contrast(heads, ta, tb, beat):
    # Both holes are hidden identically. Never expose the pre-removal counts.
    rest = heads[(abs(heads-ta) > .045) & (abs(heads-tb) > .045)]
    return option(rest, ta, beat) - option(rest, tb, beat)


def prepare(cache, frames, meta):
    with (frames / "frames.csv").open(encoding="utf-8-sig") as f:
        thresholds = {(r["id"], int(r["slot"])): float(r["threshold"])
                      for r in csv.DictReader(f) if r["input"] == "augmented"}
    source = {}
    for r in cases(cache):
        k = r["id"], r["slot"]
        p = np.load(frames / f"augmented-{k[0]}-{k[1]}.npy")
        pred = p[p[:, 1] >= thresholds[k], 0]
        source[k] = (np.array(r["times"]), pred, 4 * grid(100, r["bpm"])[1])
    edited, audio = [], []
    for song, slot, i, j, _, _ in meta:
        true, pred, beat = source[song, slot]
        a, b = i*beat/4, j*beat/4
        edited.append(contrast(true, a, b, beat))
        audio.append(contrast(pred, a, b, beat))
    return np.stack(edited), np.stack(audio)


def study(songs, z, edit_ctx, estimated_ctx):
    # Train on reference contexts of training songs only. Transferring to noisy
    # predicted contexts at test time is deliberately a distribution-shift test.
    res = {k: np.zeros(len(songs)) for k in ("base", "ctx_only", "editing", "estimated")}
    for tr, te in folds(songs):
        for k, x in (("base", z), ("ctx_only", edit_ctx), ("editing", np.c_[z, edit_ctx])):
            model = ExtraTreesClassifier(n_estimators=150, max_features=.35, min_samples_leaf=6,
                                         n_jobs=3, random_state=452)
            model.fit(np.vstack([x[tr], -x[tr]]), np.repeat([1, 0], tr.sum()))

            def vote(v):
                y = model.predict_proba(v)[:, 1] - model.predict_proba(-v)[:, 1]
                return .5 + .5*np.sign(y)

            res[k][te] = vote(x[te])
            if k == "editing":
                res["estimated"][te] = vote(np.c_[z[te], estimated_ctx[te]])
    return res


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("frames", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    kinds = ["phase", "stems", "dsh", "muq"]
    meta, parts = dataset(args.cache, kinds)
    songs = np.array([v[0] for v in meta])
    z = np.column_stack([parts[k] for k in ["base", *kinds]])
    results = study(songs, z, *prepare(args.cache, args.frames, meta))
    report(args.out, meta, results)
