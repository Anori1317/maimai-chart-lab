"""Compare fixed representations by held-out song. The model only sees pair differences."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from corpus import FOLD
from pairs import dataset

VARIANTS = {
    "base": (),
    "muq": ("muq",),
    "phase": ("phase",),
    "stems": ("stems",),
    "dsh": ("dsh",),
    "no_muq": ("phase", "stems", "dsh"),
    "all": ("phase", "stems", "dsh", "muq"),
}


def folds(songs):
    ids = np.array([FOLD[s] for s in songs])
    for k in range(5):
        train, test = ids != k, ids == k
        if set(songs[train]) & set(songs[test]) or not test.any():
            raise ValueError("bad group partition")
        yield train, test


def predict(z, songs):
    y = np.zeros(len(songs))
    for tr, te in folds(songs):
        m = ExtraTreesClassifier(n_estimators=150, max_features=.35, min_samples_leaf=6,
                                 n_jobs=3, random_state=452)
        m.fit(np.vstack([z[tr], -z[tr]]), np.repeat([1, 0], tr.sum()))
        y[te] = m.predict_proba(z[te])[:, 1] - m.predict_proba(-z[te])[:, 1]
    return .5 + .5 * np.sign(y)


def compare(songs, ref, new):
    groups = sorted(set(songs))
    delta = np.array([(new[songs == s] - ref[songs == s]).mean() for s in groups])
    draws = np.random.default_rng(704).integers(0, len(groups), (5000, len(groups)))
    lo, hi = np.quantile(delta[draws].mean(1), [.025, .975])
    return dict(micro=float(new.mean()), macro=float(np.mean([new[songs == s].mean() for s in groups])),
                delta=float(delta.mean()), low=float(lo), high=float(hi),
                won=int(sum(delta > 0)), lost=int(sum(delta < 0)),
                fixed=int(sum(new > ref)), broken=int(sum(new < ref)))


def report(out, meta, results):
    out.mkdir(exist_ok=True, parents=True)
    songs = np.array([v[0] for v in meta])
    if set(songs) != set(FOLD):
        raise ValueError("missing song")
    summary = {}
    for k, y in results.items():
        summary[k] = compare(songs, results["base"], y)
        print(k, {key: round(v, 5) for key, v in summary[k].items()}, flush=True)
    if "no_muq" in results and "all" in results:
        summary["all_vs_no_muq"] = compare(songs, results["no_muq"], results["all"])
    (out / "scores.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    with (out / "pairs.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "slot", "kept_grid", "omitted_grid", "kept_s", "omitted_s", *results])
        for i, r in enumerate(meta):
            w.writerow([*r, *(y[i] for y in results.values())])
    with (out / "songs.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "fold", "pairs", *results])
        for s in sorted(FOLD):
            mask = songs == s
            w.writerow([s, FOLD[s], mask.sum(), *(y[mask].mean() for y in results.values())])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    args = p.parse_args()
    variants = list(dict.fromkeys(["base", *args.variants]))
    kinds = sorted({k for v in variants for k in VARIANTS[v]})
    meta, parts = dataset(args.cache, kinds)
    songs = np.array([row[0] for row in meta])
    results = {"flux": .5 + .5 * np.sign(parts["base"][:, 0])}
    for v in variants:
        z = np.column_stack([parts["base"], *(parts[k] for k in VARIANTS[v])])
        results[v] = predict(z, songs)
        print(v, z.shape, results[v].mean(), flush=True)
    report(args.out, meta, results)


if __name__ == "__main__":
    main()
