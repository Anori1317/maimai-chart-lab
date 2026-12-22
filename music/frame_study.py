"""M3: rerun the original 10 ms onset task on a shared timeline, with two feature sets."""
import argparse
import csv
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import find_peaks
from sklearn.ensemble import HistGradientBoostingClassifier

from corpus import cases, FOLD
from pairs import dsh_features, grid, muq_features, sample, stems_features


def original(a, bpm):
    """Reproduce the previous local and 8/24-beat feature ordering, excluding position."""
    beats = np.arange(len(a)) / 100 * bpm / 60
    flux = a[:, -2]
    avg = uniform_filter1d(flux, 101)
    ix = np.arange(len(a))
    parts = [a, sample(a[:, :7], ix+2), sample(a[:, :7], ix-2),
             sample(a[:, 7:14], ix-6), sample(a[:, 7:14], ix+6),
             maximum_filter1d(a[:, :7], 5, axis=0), avg, flux/(.01+avg)]
    for d in (1, 2, 3, 4, 6, 8):
        parts.append(abs(beats*d - np.round(beats*d)))
    for n in (15, 51, 201):
        parts.extend([uniform_filter1d(a[:, [0, 3, 6, 15]], n, axis=0),
                      maximum_filter1d(flux, n)])
    for delta in (-1, -.5, -.25, .25, .5, 1):
        parts.append(sample(maximum_filter1d(flux, 5), ix+round(6000/bpm*delta)))
    step = grid(len(a), bpm)[1]
    f = a[:, [0, 3, 6, 8, 10, 12, 14, 15]]
    near, far = [uniform_filter1d(f, round(n*step*100), axis=0, mode="nearest")
                 for n in (32, 96)]
    parts.extend([(near-f.mean(0))/(f.std(0)+1e-6), near-far, near, far])
    return np.column_stack(parts).astype("f")


def training_mask(times, n, key):
    h = times * 100
    i = np.arange(n)
    j = np.searchsorted(h, i)
    dist = np.minimum(abs(h[j-1]-i), abs(h[np.minimum(j, len(h)-1)]-i))
    y = dist <= 1
    return y, y | ((dist > 2.5) & (np.random.default_rng(int(key)).random(n) < .38))


def prepare(cache, out):
    rows = cases(cache)
    prev = None
    for r in rows:
        key = r["id"]
        if key != prev:
            def load(name):
                return np.load(cache / f"{key}-{name}.npy")
            a = load("base")
            x = original(a, r["bpm"])
            width = x.shape[1]
            t = np.arange(len(x))/100
            # MuQ descriptors at their native frame rate. The lag features here
            # describe 80 to 1280 ms, independent of tempo.
            u = load("muq")
            mx = muq_features(u, np.arange(len(u))/25)
            full = np.c_[x, sample(mx, np.rint(t*25).astype(int)),
                         stems_features(load("stems"), t), dsh_features(load("dsh"), t)]
            dst = out / f"{key}-frames.npy"
            np.save(dst, full.astype("f"))
            prev = key
        r["path"] = dst
        r["times"] = np.array(r["times"])
        r["y"], r["mask"] = training_mask(r["times"], len(x), key)
        r["fold"] = FOLD[key]
    return rows, width


def match(heads, pred):
    # Greedy one-to-one alignment in sorted seconds, as in the original frame study.
    j = 0
    hit = np.zeros(len(pred), bool)
    for t in heads:
        while j < len(pred) and pred[j] < t - .025:
            j += 1
        if j < len(pred) and pred[j] <= t + .025:
            hit[j] = True
            j += 1
    return hit


def choose(rows):
    total = sum(len(r["times"]) for r in rows)

    def score(th):
        correct = proposed = 0
        for r in rows:
            p = r["peaks"]
            pred = p[p[:, 1] >= th, 0]
            proposed += len(pred)
            correct += match(r["times"], pred).sum()
        return 2 * correct / (total + proposed)
    return max(np.arange(.03, .99, .01), key=score)


def sparse_counts(r, pred, hit):
    step = 32 * grid(len(r["y"]), r["bpm"])[1]
    edges = np.arange(int(len(r["y"])/100/step)+1)*step
    counts = np.diff(np.searchsorted(r["times"], edges-1e-6))
    sparse = np.r_[counts/step <= 2, False]
    mask = sparse[np.minimum(np.searchsorted(edges, pred+1e-6, side="right")-1, len(counts))]
    return (mask & ~hit).sum(), (mask & hit).sum()


def train_detector(train, end=None):
    model = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=23,
                min_samples_leaf=65, learning_rate=.095, l2_regularization=2,
                early_stopping=False, random_state=47)
    x = np.vstack([np.load(r["path"], mmap_mode="r")[r["mask"], :end] for r in train])
    model.fit(x, np.concatenate([r["y"][r["mask"]] for r in train]))
    return model


def peaks(model, path, end=None):
    p = model.predict_proba(np.load(path, mmap_mode="r")[:, :end])[:, 1]
    ix = find_peaks(np.r_[-1, p, -1], distance=4)[0]-1
    return np.c_[ix/100, p[ix]]


def run(rows, width, out, w):
    for k in range(5):
        val = [r for r in rows if r["fold"] == (k+1) % 5]
        test = [r for r in rows if r["fold"] == k]
        train = [r for r in rows if r["fold"] not in {k, (k+1) % 5}]
        for name, end in (("legacy", width), ("augmented", None)):
            model = train_detector(train, end)
            for r in val + test:
                r["peaks"] = peaks(model, r["path"], end)
            th = choose(val)
            for r in test:
                p = r["peaks"]
                np.save(out / f"{name}-{r['id']}-{r['slot']}.npy", p)
                pred = p[p[:, 1] >= th, 0]
                hit = match(r["times"], pred)
                w.writerow([name, r["id"], r["slot"], k, repr(float(th)), hit.sum(), len(pred),
                            len(r["times"]), *sparse_counts(r, pred, hit)])
            print(k, name, round(th, 2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    rows, width = prepare(args.cache, args.out)
    print("local+context columns", width, flush=True)
    with (args.out / "frames.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(["input", "id", "slot", "fold", "threshold", "hits", "predicted", "total",
                    "sparse_fp", "sparse_hits"])
        run(rows, width, args.out, w)
