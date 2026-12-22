"""Recheck frame counts and stratify full eight-beat windows by song position."""
import argparse
import csv
from pathlib import Path
import numpy as np

from corpus import cases
from frame_study import match, sparse_counts
from pairs import grid


def read(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def stats(rows):
    h, n, total, f, s = np.sum([[int(r[k]) for k in ("hits", "predicted", "total",
                                    "sparse_fp", "sparse_hits")] for r in rows], axis=0)
    return [2*h/(n+total), h/n, h/total, int(h), int(n), int(total), int(f), int(s)]


def audit(cache, frames, rerank):
    data = read(frames / "frames.csv") + read(rerank)
    scores = {}
    rows = cases(cache)
    for name in ("legacy", "augmented", "rerank"):
        by_chart = [x for x in data if x["input"] == name]
        keys = {(x["id"], int(x["slot"])): x for x in by_chart}
        if len(keys) != len(rows) or len(keys) != len(by_chart):
            raise ValueError("incomplete results")
        print(name, "F1, P, R, hits, proposed, available, sparse FP, sparse hits", stats(by_chart))
        scores[name] = np.array([stats([x for x in by_chart if x["id"] == i])[0]
                                 for i in sorted({r["id"] for r in rows})])
        if name == "rerank":
            print("swapped", sum(int(r["moved"]) for r in by_chart))
            continue
        interior = np.zeros(4, dtype=int)
        for r in rows:
            i, j = r["id"], r["slot"]
            result = keys[i, j]
            t = np.array(r["times"])
            p = np.load(frames / f"{name}-{i}-{j}.npy")
            pred = p[p[:, 1] >= float(result["threshold"]), 0]
            hit = match(t, pred)
            n = len(np.load(cache / f"{i}-base.npy", mmap_mode="r"))
            info = dict(times=t, bpm=r["bpm"], y=range(n))
            if (hit.sum(), len(pred), len(t), *sparse_counts(info, pred, hit)) != tuple(
                    int(result[key]) for key in ("hits", "predicted", "total", "sparse_fp", "sparse_hits")):
                raise ValueError(f"cannot reproduce {name} {i} {j}")
            duration = n / 100
            step = 32*grid(n, r["bpm"])[1]
            edges = np.arange(int(duration/step)+1)*step
            density = np.diff(np.searchsorted(t, edges-1e-6)) / step
            for w, d in enumerate(density):
                if not .1*duration <= edges[w] + step/2 < .9*duration:
                    continue
                mask = (pred >= edges[w]-1e-6) & (pred < edges[w+1]-1e-6)
                fp, tp = (mask & ~hit).sum(), (mask & hit).sum()
                interior += [fp, tp, fp if d <= 2 else 0, tp if d <= 2 else 0]
        print("middle 80%: FP, hits, sparse FP, sparse hits", interior)
    for a, b in [("legacy", "augmented"), ("augmented", "rerank")]:
        delta = scores[b]-scores[a]
        draws = np.random.default_rng(704).choice(delta, (5000, len(delta)))
        print(a, "to", b, "wins", (delta > 0).sum(), "losses", (delta < 0).sum(),
              "macro delta", delta.mean(), "interval", np.quantile(draws.mean(1), [.025, .975]))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("frames", type=Path)
    p.add_argument("rerank", type=Path)
    args = p.parse_args()
    audit(args.cache, args.frames, args.rerank)
