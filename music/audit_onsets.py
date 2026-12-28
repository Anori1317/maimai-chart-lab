"""A1: audit existing M3 peaks against M7 without fitting or changing any model."""
import argparse
import csv
from collections import Counter
from pathlib import Path

import numpy as np

from corpus import FOLD, cases
from groups import assign, assess, runs
from frame_study import sparse_counts


def read_table(path, column, value, expected):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r[column] == value]
    table = {(r["id"], int(r["slot"])): r for r in rows}
    if set(table) != expected or len(table) != len(rows):
        raise ValueError(f"{path}: missing, duplicate or extra charts")
    return table


def save(path, rows):
    with path.open("x", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def timing(delta):
    if not len(delta):
        return dict(n=0, median_ms=None, abs50_ms=None, abs95_ms=None)
    return dict(n=len(delta), median_ms=round(float(np.median(delta)), 3),
                abs50_ms=round(float(np.median(abs(delta))), 3),
                abs95_ms=round(float(np.percentile(abs(delta), 95)), 3))


def narrower(t, pred, tol=.0125):
    # Sensitivity only. Keep the original chronological, one-to-one assignment.
    matched = np.full(len(t), -1)
    j = 0
    for i, sec in enumerate(t):
        while j < len(pred) and pred[j] < sec - tol:
            j += 1
        if j < len(pred) and pred[j] <= sec + tol:
            matched[i] = j
            j += 1
    return matched


def inspect(t, peaks, threshold):
    keep = peaks[:, 1] >= threshold
    pred = peaks[keep, 0]
    index, hit = assign(t, pred)
    tight = narrower(t, pred)
    missing = {}
    for i in np.flatnonzero(index < 0):
        lo = np.searchsorted(peaks[:, 0], t[i]-.025)
        hi = np.searchsorted(peaks[:, 0], t[i]+.025, side="right")
        taken = keep[lo:hi].any()
        weak = (~keep[lo:hi]).any()
        kind = ("both" if weak else "neighbor") if taken else ("weak" if weak else "absent")
        missing[i] = kind
    records = []
    for i, j in runs(t):
        inside = slice(i, j+1)
        missed = [k for k in range(i, j+1) if k in missing]
        complete = not missed
        exact = complete and index[j]-index[i] == j-i
        a = np.searchsorted(pred, t[j]+.025, side="right")
        b = np.searchsorted(pred, t[j+1]-.025)
        extras = max(0, b-a)
        # Count inner insertions independently, even in an incomplete run.
        inner = int(((pred > t[i]) & (pred < t[j]) & ~hit).sum())
        state = "missing" if missed else "inside" if not exact else "after" if extras else "passed"
        reasons = Counter(missing[k] for k in missed)
        records.append(dict(start_s=round(t[i], 6), end_s=round(t[j], 6), count=j-i+1,
                            spacing_ms=round((t[i+1]-t[i])*1000, 4),
                            band="fast" if t[i+1]-t[i] < .04-1e-8 else "other",
                            state=state, miss_first=int(i in missing),
                            miss_mid=sum(i < k < j for k in missed), miss_last=int(j in missing),
                            weak=reasons["weak"], absent=reasons["absent"],
                            neighbor=reasons["neighbor"], both=reasons["both"],
                            inner_unmatched=inner, gap_extra=extras,
                            narrow_complete=int((tight[inside] >= 0).all())))
    return pred, index, hit, tight, missing, records


def audit(cache, frames, groups, out):
    charts = cases(cache)
    keys = {(r["id"], r["slot"]) for r in charts}
    frame = read_table(frames / "frames.csv", "input", "augmented", keys)
    group = read_table(groups / "groups.csv", "model", "M3", keys)
    per_chart, per_run, per_point, by_part = [], [], [], []
    for r in charts:
        sid, slot = key = r["id"], r["slot"]
        f, g = frame[key], group[key]
        t = np.asarray(r["times"])
        p = np.load(frames / f"augmented-{sid}-{slot}.npy", allow_pickle=False)
        if (p.ndim != 2 or p.shape[1] != 2 or not np.isfinite(p).all()
                or (np.diff(p[:, 0]) <= 0).any() or (np.diff(t) <= 0).any()):
            raise ValueError(f"bad timeline {key}")
        th = float(f["threshold"])
        pred, idx, hit, tight, missing, records = inspect(t, p, th)
        n = len(np.load(cache / f"{sid}-base.npy", mmap_mode="r"))
        sf, sh = sparse_counts(dict(times=t, bpm=r["bpm"], y=range(n)), pred, hit)
        counts = dict(fold=FOLD[sid], hits=int(hit.sum()), predicted=len(pred),
                      total=len(t), sparse_fp=int(sf), sparse_hits=int(sh))
        if any(int(row[k]) != v for row in (f, g) for k, v in counts.items()):
            raise ValueError(f"M3 mismatch {key}")
        expected = [int(g[k]) for k in ("groups", "start", "end", "complete", "exact",
                                         "clean", "exact_clean")]
        states = Counter(r["state"] for r in records)
        total, _, _, complete, exact, clean, passed = expected
        if (list(assess(t, pred, idx)) != expected or
                [states[k] for k in ("missing", "inside", "after", "passed")] !=
                [total-complete, complete-exact, exact-passed, passed] or
                sum(r["gap_extra"] == 0 for r in records) != clean):
            raise ValueError(f"M7 mismatch {key}")
        tag = dict(id=sid, slot=slot)
        per_run.extend({**tag, **v} for v in records)
        matched = idx >= 0
        delta = np.full(len(t), np.nan)
        delta[matched] = (pred[idx[matched]] - t[matched])*1000
        for i, sec in enumerate(t):
            per_point.append(dict(**tag, reference_s=round(sec, 6), outcome=missing.get(i,"hit"),
                                  delta_ms=round(delta[i], 3) if matched[i] else "",
                                  narrow_hit=int(tight[i] >= 0)))
        part = np.where(t < n*.001, "intro", np.where(t < n*.009, "middle", "ending"))
        for label in ("intro", "middle", "ending"):
            by_part.append(dict(**tag, part=label, **timing(delta[matched & (part == label)])))
        per_chart.append(dict(**tag, **counts, groups=total, missing=states["missing"],
                              inside=states["inside"], after=states["after"], passed=states["passed"],
                              narrow_hits=int((tight >= 0).sum()), **timing(delta[matched])))
    out.mkdir(exist_ok=False, parents=True)
    for k, rows in [("charts", per_chart), ("runs", per_run), ("points", per_point), ("parts", by_part)]:
        save(out / (k+".csv"), rows)
    print("charts, points, runs", len(per_chart), len(per_point), len(per_run))
    print("matched", timing(np.array([r["delta_ms"] for r in per_point if r["outcome"] == "hit"])))
    print("reference outcomes", Counter(r["outcome"] for r in per_point))
    print("narrow hits", sum(r["narrow_hits"] for r in per_chart))
    for band in ("fast", "other"):
        subset = [r for r in per_run if r["band"] == band]
        print(band, len(subset), Counter(r["state"] for r in subset))
        print({k: sum(r[k] for r in subset) for k in
               ("weak","absent","neighbor","both","miss_first","miss_mid","miss_last","narrow_complete")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("cache", "frames", "groups", "out"):
        parser.add_argument(arg, type=Path)
    audit(**vars(parser.parse_args()))
