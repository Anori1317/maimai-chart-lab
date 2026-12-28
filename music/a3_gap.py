"""A3-1. One optional existing peak per disjoint predicted string."""
from bisect import bisect_left

import numpy as np

from groups import assign, runs
from pairs import grid


def propose(peaks, threshold, bpm):
    """Label-free. Return frozen times, [start,end,option] and insert-minus-keep features."""
    if (peaks.ndim != 2 or peaks.shape[1] != 2 or not np.isfinite(peaks).all()
            or np.any(np.diff(peaks[:, 0]) < .04-1e-8)):
        raise ValueError("invalid M3 peaks")
    t, p = peaks.T
    keep = np.flatnonzero(p >= threshold)
    b = t[keep]
    beat = grid(100, bpm)[1]*4
    steps = beat / np.array([2, 3, 4, 6, 8])
    candidates = []
    for i, (a, z) in enumerate(zip(keep, keep[1:])):
        d = (t[z]-t[a])/2
        if z-a < 2 or not .04-1e-8 <= d <= .2+1e-8:
            continue
        mid = t[a]+d
        k = a+1+np.argmin(abs(t[a+1:z]-mid))
        if abs(t[k]-mid) > min(.025, .30*d)+1e-8:
            continue
        tol = min(.024, .28*d)
        l, r = i, i+1
        while l and abs(b[l]-b[l-1]-d) <= tol:
            l -= 1
        while r+1 < len(b) and abs(b[r+1]-b[r]-d) <= tol:
            r += 1
        # A two-anchor triple needs independent support from beat position.
        phase = np.abs(mid-steps*np.rint(mid/steps))
        pulse = np.min(np.maximum(abs(steps-d), phase))
        if r-l+2 > 12 or b[r]-b[l] > 4*beat or (r-l == 1 and pulse > tol):
            continue
        candidates.append((l-r, pulse, abs(t[k]-mid), i, k, l, r, d))
    used = np.zeros(len(b), bool)
    chosen = []
    for _, pulse, err, i, k, l, r, d in sorted(candidates):
        if used[l:r+1].any():
            continue
        used[l:r+1] = True
        # The unchanged alternative contributes no new landing.
        x = [1., p[k], threshold-p[k], err, err/d, pulse/d, d, d/beat,
             i-l, r-i-1, r-l, p[keep[i]], p[keep[i+1]], p[keep[l:r+1]].mean()]
        for step in steps:
            x.extend([abs(d-step)/step, abs(t[k]/step-round(t[k]/step))])
        for sign, anchor in ((-1, i), (1, i+1)):
            for offset in (1, 2, 3, 4):
                j = anchor + sign*offset
                if 0 <= j < len(b):
                    x.extend([abs(b[j]-b[anchor])/d, p[keep[j]]])
                else:
                    x.extend([20., 0.])
            for beats in (1, 2, 4):
                left, right = np.searchsorted(t, t[k]+sign*beat*beats+np.array([-.025, .025]))
                x.append(p[left:right].max(initial=0.))
        chosen.append((t[k], b[l], b[r], x))
    chosen.sort()
    windows = np.array([[l, r, sec] for sec, l, r, _ in chosen]).reshape(-1, 3)
    features = np.array([x for *_, x in chosen], dtype=float).reshape(-1, 46)
    return b, windows, features


def merge(base, add):
    return np.sort(np.r_[base, add])


def group_scores(t, pred, idx):
    """M7 exact-and-clean plus the actual number of extraneous gap points."""
    out = []
    for i, j in runs(t):
        lo, hi = t[j]+.025, t[j+1]-.025
        extra = max(0, pred.searchsorted(hi)-pred.searchsorted(lo, side="right"))
        exact = (idx[i:j+1] >= 0).all() and idx[j]-idx[i] == j-i
        out.append((i, j, bool(exact and not extra), int(extra)))
    return out


def oracle(t, base, options):
    """Exact optimum over every binary choice. No oracle output is used for fitting.

    Scan predictions in order. The next available reference and an unbroken
    exact prefix are sufficient for all future transitions. A point strictly
    within a protected gap cannot match anything; inserting it is dominated
    by skipping it. Thus only base gap errors need to be checked here.
    """
    scores = group_scores(t, base, assign(t, base)[0])
    starts = {i for i, *_ in scores}
    ends = {j: int(old) for _, j, old, extra in scores if not extra}
    reachable = set()
    # score is (passed, previously passed retained, negative edit count).
    states = {(0, False): ((0, 0, 0), ())}
    upper = t+.025
    for sec, optional in sorted([(s, False) for s in base]+[(s, True) for s in options]):
        lo = bisect_left(upper, sec)
        nxt = states.copy() if optional else {}
        for (cursor, streak), (score, path) in states.items():
            j = max(lo, cursor)
            if j < len(t) and t[j]-.025 <= sec:
                ok = j in starts or (streak and cursor == j)
                if ok and j in ends:
                    reachable.add(j)
                    score = score[0]+1, score[1]+ends[j], score[2]
                key = j+1, ok
            elif optional:
                continue
            else:
                key = j, False
            if optional:
                score = score[0], score[1], score[2]-1
                path = path+(sec,)
            if key not in nxt or score > nxt[key][0]:
                nxt[key] = score, path
        states = nxt
    best, path = max(states.values())
    pred = merge(base, path)
    check = group_scores(t, pred, assign(t, pred)[0])
    assert sum(v[2] for v in check) == best[0]
    return np.asarray(path), reachable


def preference(t, base, options):
    """One extra point changes FN+FP by exactly +/-1. No tie is possible."""
    original = assign(t, base)[1].sum()
    return np.array([assign(t, merge(base, [s]))[1].sum() > original for s in options])


def confidence(model, x):
    if not len(x):
        return np.empty(0)
    return .5 + .5*(model.predict_proba(x)[:, 1]-model.predict_proba(-x)[:, 1])
