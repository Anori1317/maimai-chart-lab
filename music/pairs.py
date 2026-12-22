"""Match nearby sounds as in the original 1819-pair study. All columns are audio-only."""
import hashlib
import json
import numpy as np
from scipy.ndimage import uniform_filter1d

from corpus import cases


def grid(n, bpm):
    if not np.isfinite(bpm) or bpm <= 0:
        raise ValueError("invalid tempo")
    while bpm < 135:
        bpm *= 2
    while bpm >= 270:
        bpm /= 2
    return np.arange(0, n / 100, 15 / bpm)


def sample(a, indices):
    return a[np.clip(indices, 0, len(a) - 1)]


def base(a, t):
    idx = np.minimum(np.rint(t * 100).astype(int), len(a) - 1)
    loc = np.stack([sample(a, idx + j) for j in range(-2, 3)], 1).max(1)
    strength = loc[:, 14]
    rel = loc[:, :7] / (.02 + loc[:, :7].sum(1, keepdims=True))
    env = np.column_stack([sample(a, idx + j)[:, 7:14] for j in (-5, 0, 5)])
    local = np.c_[strength, loc, rel, env]
    ctx = [local]
    for k in (1, 2, 4, 8, 16, 32):
        left = sample(loc, np.arange(len(t)) - k)
        right = sample(loc, np.arange(len(t)) + k)
        ctx.extend([left[:, 14], right[:, 14],
                    np.mean(abs(left - loc), 1), np.mean(abs(right - loc), 1)])
    for k in (5, 17, 65):
        ctx.append(loc - uniform_filter1d(loc, k, axis=0))
    return np.column_stack(ctx)


def labels(row, t, strength):
    dist = np.min(abs(t[:, None] - np.array(row["times"])[None, :]), axis=1)
    ok = (strength >= np.quantile(strength, .5)) & (t > .25) & (t < t[-1] - .25)
    for start, end in row["spans"]:
        if start < end:
            ok &= (t < start - .03) | (t > end + .03)
    return ok & (dist <= .015), ok & (dist >= .045)


def match(t, v, yes, no):
    candidates = []
    for i in np.flatnonzero(yes):
        start = i // 32 * 32
        for j in np.flatnonzero(no[start:start + 32]) + start:
            if min(i % 4, 4 - i % 4) != min(j % 4, 4 - j % 4) or abs(t[j] - t[i]) < .1:
                continue
            d = abs(np.log(max(v[i], 1e-6) / max(v[j], 1e-6)))
            if d <= np.log(1.2):
                candidates.append((d, i, j))
    used = set()
    for _, i, j in sorted(candidates):
        if i not in used and j not in used:
            used.update([i, j])
            yield i, j


def muq_features(x, t):
    # Contrast at and around each grid point. No high-dimensional fitting to these 34 songs.
    idx = np.rint(t * 25).astype(int)
    offsets = np.arange(len(t))
    blocks = []
    for level in range(x.shape[1]):
        layer = x[:, level].astype("f")
        layer -= layer.mean(0)
        norm = np.linalg.norm(layer, axis=1)
        z = layer / np.maximum(norm[:, None], 1e-6)
        center = sample(z, idx)

        def cosine(l, r):
            return np.einsum("ij,ij->i", l, r)

        blocks.extend([sample(norm, idx), sample(norm, idx+1) - sample(norm, idx-1)])
        for d in (1, 2, 4):
            left, right = sample(z, idx-d), sample(z, idx+d)
            blocks.extend([cosine(left, right), cosine(left, center), cosine(right, center)])
        for s in (2, 4, 8, 16, 32):
            for direction in (-1, 1):
                blocks.append(cosine(center, sample(center, offsets + direction * s)))
    return np.column_stack(blocks)


def stems_features(x, t):
    idx = np.rint(t * 100).astype(int)
    peaks = np.stack([sample(x, idx + d) for d in range(-2, 3)]).max(0)
    avg = uniform_filter1d(x[:, :, -1], 5, axis=0)
    before, after = sample(avg, idx-4), sample(avg, idx+4)
    return np.c_[peaks.reshape(len(t), -1), before, after, after - before,
                 peaks[:, :, -1] - sample(uniform_filter1d(avg, 101, axis=0), idx)]


def dsh_features(x, t):
    # Median onset envelope of mix, harmonic part, residual. Same hop as sheet_engine.
    idx = np.rint(t * 22050 / 512).astype(int)
    peak = np.stack([sample(x, idx+d) for d in (-1, 0, 1)]).max(0)
    return np.c_[peak, peak - sample(uniform_filter1d(x, 41, axis=0), idx),
                 sample(x, idx-2), sample(x, idx+2)]


def features(cache, r, kinds):
    def load(k):
        return np.load(cache / f"{r['id']}-{k}.npy", allow_pickle=False)

    a = load("base")
    t = grid(len(a), r["bpm"])
    x = {"base": base(a, t)}
    if "phase" in kinds:
        i = np.arange(len(t))
        x["phase"] = np.column_stack([i % d for d in (4, 8, 16, 32)] +
                                     [i % d == 0 for d in (8, 16, 32)]).astype("f")
    for kind, fn, rate in (("muq", muq_features, 25), ("stems", stems_features, 100),
                           ("dsh", dsh_features, 22050/512)):
        if kind in kinds:
            y = load(kind)
            if abs(len(y)/rate - len(a)/100) > .08:
                raise ValueError(f"audio duration mismatch {kind}")
            x[kind] = fn(y, t)
    return t, x


def dataset(cache, kinds):
    meta = []
    parts = {k: [] for k in ["base", *kinds]}
    prev = None
    for r in cases(cache):
        if r["id"] != prev:
            t, x = features(cache, r, kinds)
            prev = r["id"]
        v = x["base"][:, 0]
        pairs = list(match(t, v, *labels(r, t, v)))
        for i, j in pairs:
            meta.append((prev, r["slot"], i, j, round(t[i], 5), round(t[j], 5)))
        for k in parts:
            parts[k].extend(x[k][i] - x[k][j] for i, j in pairs)
    canonical = [[str(v) for v in m] for m in meta]
    fingerprint = hashlib.sha256(json.dumps(canonical).encode()).hexdigest()
    if len(meta) != 1819 or fingerprint != "f831d830955f729c54e81a0e2de4d4e781ba6f3c247d2be7eaef8b1c74230348":
        raise ValueError(f"historical pairs changed ({len(meta)}, {fingerprint})")
    return meta, {k: np.stack(v) for k, v in parts.items()}
