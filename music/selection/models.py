"""D28 point network, D29 five-cell decoding and strict reference metrics."""
import numpy as np
import torch
from torch import nn
from numba import njit
device = 'cuda' if torch.cuda.is_available() else 'cpu'

def assign(t, pred):
    """M3 matching, retaining both directions of the assignment."""
    index = np.full(len(t), -1)
    j = 0
    for i, sec in enumerate(t):
        while j < len(pred) and pred[j] < sec - 0.025:
            j += 1
        if j < len(pred) and pred[j] <= sec + 0.025:
            index[i] = j
            j += 1
    hit = np.zeros(len(pred), bool)
    hit[index[index >= 0]] = True
    return (index, hit)

def chains(t, speed):
    d = np.diff(t)
    ok = (np.abs(d - 15 / speed[:-1]) <= 0.004) & (speed[:-1] == speed[1:])
    i = 0
    while i < len(ok):
        if not ok[i]:
            i += 1
            continue
        j = i + 1
        while j < len(ok) and ok[j]:
            j += 1
        if j - i >= 2:
            yield (i, j)
        i = j

def label(t, speed, ref):
    j = np.searchsorted(t, ref * 1000).clip(1, len(t) - 1)
    j -= abs(t[j - 1] - ref * 1000) <= abs(t[j] - ref * 1000)
    y = np.zeros((len(t), 5), dtype='f')
    y[j, 0] = 1
    for i, k in chains(ref, speed[j]):
        y[j[i:k + 1], 1] = 1
        y[j[i + 1:k], 2] = 1
        if k < len(ref) - 1 and ref[k + 1] - ref[k] > 1.4 * 15 / speed[j[k]]:
            y[j[k], 3] = 1
            y[j[k] + 1:j[k + 1], 4] = 1
    return (y, ref)

def choose(t, pr, th=None, n=None):
    if n == 0:
        return np.array([], int)
    used = np.zeros(len(t), bool)
    keep = []
    for i in np.argsort(-pr, kind='stable'):
        if th is not None and pr[i] < th:
            break
        if used[i]:
            continue
        keep.append(i)
        used[t.searchsorted(t[i] - 38.999):t.searchsorted(t[i] + 38.999, 'right')] = True
        if n is not None and len(keep) == n:
            break
    return np.array(sorted(keep), int)

def assess(t, p, span):
    m, h = assign(t, p)
    ok = m >= 0
    stats = dict(groups=0, full=0, clean=0, strict=0, triples=0, triple_ok=0, tail=0, members=0, member_hit=0)
    for i, j in span:
        stats['members'] += j - i + 1
        stats['member_hit'] += int(ok[i:j + 1].sum())
        if j + 1 == len(t):
            stats['tail'] += 1
            continue
        full = ok[i:j + 1].all() and m[j] - m[i] == j - i
        gap = p.searchsorted(t[j] + 0.025, 'right') >= p.searchsorted(t[j + 1] - 0.025)
        stats['groups'] += 1
        stats['full'] += int(full)
        stats['clean'] += int(gap)
        stats['strict'] += int(full and gap)
        if j - i == 2:
            stats['triples'] += 1
            stats['triple_ok'] += int(full and gap)
    return (stats, m, h)

class Unit(nn.Module):

    def __init__(self, d):
        super().__init__()
        self.seq = nn.Sequential(nn.BatchNorm1d(64), nn.SiLU(), nn.Conv1d(64, 64, 5, padding=2 * d, dilation=d), nn.BatchNorm1d(64), nn.SiLU(), nn.Dropout(0.15), nn.Conv1d(64, 64, 1))

    def forward(self, x):
        return x + self.seq(x)

def net(n):
    return nn.Sequential(nn.Conv1d(n, 64, 1), *[Unit(d) for d in [1, 2, 3, 6, 12, 24, 48]], nn.BatchNorm1d(64), nn.SiLU(), nn.Conv1d(64, 5, 1)).to(device)

@torch.inference_mode()
def predict(model, x):
    model.eval()
    return model(torch.tensor(x.T.copy(), device=device)[None])[0].sigmoid().cpu().numpy()

def inputs(x, t, s, ref=None):
    ix = np.flatnonzero(x[:, -8] == 1)
    z = np.column_stack([x[ix], x[(ix - 1).clip(min=0), :16], x[(ix + 1).clip(max=len(t) - 1), :16]])
    if ref is None:
        return (z, t, s, ix)
    y, _ = label(t, s, ref)
    notes = y[ix, 0].astype('i')
    code = sum((np.roll(notes, h) * 2 ** h for h in range(5)))
    code[:4] = 0
    allowed = np.ones(len(code), 'f')
    allowed[:4] = 0
    for j in np.flatnonzero(abs(np.diff(t[ix]) - 15000 / s[ix[:-1]]) > 0.1):
        allowed[j + 1:j + 5] = 0
    return np.column_stack([z, notes, code, allowed]).astype('f')

def jointnet():
    return nn.Sequential(nn.Conv1d(301, 64, 1), *[Unit(d) for d in [1, 2, 4, 8, 16, 32]], nn.BatchNorm1d(64), nn.SiLU(), nn.Conv1d(64, 33, 1)).to(device)

@njit
def solve(scores, allowed, k):
    n = len(scores)
    parent = np.zeros((n, k + 1, 16), np.uint8)
    prev = np.full((k + 1, 16), -1e+25)
    prev[0, 0] = 0.0
    for i in range(n):
        nxt = np.full((k + 1, 16), -1e+25)
        for c in range(max(0, k - (n - i - 1)), min(i + 1, k) + 1):
            for m in range(16):
                bit = m % 2
                last = c - bit
                if last < 0 or (bit and (not allowed[i])):
                    continue
                p = m // 2
                left = prev[last, p] + scores[i, m]
                right = prev[last, p + 8] + scores[i, m + 16]
                if right > left:
                    nxt[c, m] = right
                    parent[i, c, m] = 1
                else:
                    nxt[c, m] = left
        prev = nxt
    m = np.argmax(prev[k])
    best = prev[k, m]
    assert best > -1000000000000000.0
    y = np.zeros(n, np.bool_)
    count = k
    for i in range(n - 1, -1, -1):
        up = parent[i, count, m]
        y[i] = m % 2 == 1
        count -= m % 2
        m = m // 2 + 8 * up
    assert count == 0
    return (y, best)

def test():
    rng = np.random.default_rng(29)
    for n in range(2, 11):
        for rep in range(6):
            s = rng.normal(size=(n, 32))
            eligible = rng.random(n) > 0.2
            k = int(rng.integers(0, sum(eligible) + 1))
            y, score = solve(s, eligible, k)
            options = []
            for mask in range(2 ** n):
                if mask.bit_count() != k or any((not eligible[j] and mask >> n - j - 1 & 1 for j in range(n))):
                    continue
                options.append(sum((s[j, mask >> n - j - 1 & 31] for j in range(n))))
            assert abs(score - max(options)) < 1e-06

@torch.inference_mode()
def prepare(x, t, s, point, joint):
    z, _, _, ix = inputs(x, t, s)
    logits = joint(torch.tensor(z.T.copy(), device=device)[None])[0].T.cpu().numpy()
    base = predict(point, x)[0]
    chosen = choose(t, base, 0.65)
    pos = np.zeros(len(t), bool)
    pos[chosen] = True
    regular = np.zeros(len(t), bool)
    regular[ix] = True
    forced = t[pos & ~regular]
    allowed = np.ones(len(ix), bool)
    if len(forced):
        idx = forced.searchsorted(t[ix])
        allowed = np.minimum(abs(t[ix] - forced[(idx - 1).clip(min=0)]), abs(t[ix] - forced[idx.clip(max=len(forced) - 1)])) >= 38.999
    assert np.all(allowed[pos[ix]])
    p = base[ix].clip(0.0001, 0.9999)
    unary = 0.6 * np.log(p / (1 - p)) + 0.4 * logits[:, 32]
    dif = np.abs(np.diff(t[ix]) - 15000 / s[ix[:-1]])
    cuts = np.r_[0, np.flatnonzero((dif > 0.1) | (s[ix[1:]] != s[ix[:-1]])) + 1, len(ix)]
    return (t, ix, logits[:, :32], chosen, allowed, pos, forced, unary, cuts)

def decode(row, strength):
    t, ix, logits, chosen, allowed, pos, forced, unary, cuts = row
    out = [forced]
    fallback = 0
    for l, u in zip(cuts, cuts[1:]):
        n = u - l
        sel = pos[ix[l:u]]
        local = t[ix[l:u]]
        if n < 8 or min(np.diff(local)) < 39:
            out.append(local[sel])
            fallback += n
            continue
        a = logits[l:u].astype('d') * (strength / 5)
        a[:4] = 0
        a[:, 1::2] += unary[l:u, None]
        allow = allowed[l:u].copy()
        if l > 0:
            allow[0] = sel[0]
            a[0, 1::2] += 200 * sel[0]
        if u < len(ix):
            allow[-1] = sel[-1]
            a[-1, 1::2] += 200 * sel[-1]
        y, v = solve(a, allow, int(sel.sum()))
        out.append(local[y])
    pred = np.sort(np.concatenate(out))
    assert len(pred) == len(chosen) and np.all(np.diff(pred) >= 38.998)
    return (pred, fallback)
