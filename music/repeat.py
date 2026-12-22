"""M9: given one short rhythm, find its next occurrence in four beats.

Only the seed start, length and interval are given to the model. Full reference
times are used to build evaluation targets, never to define the search horizon.
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from corpus import cases, FOLD
from groups import runs
from pairs import grid
from templates import peak_support
from stack_study import peak_lists


def candidates(start, d, n, beat, duration):
    # Only complete four-beat lookaheads, independent of the reference ending.
    if start + 4*beat + (n-1)*d > duration:
        return np.array([])
    return start + d*np.arange(n+1, int(np.floor(4*beat/d+1e-6))+1)


def next_target(spans, i, beat):
    start, d, n = spans[i]
    for other, delta, length in spans[i+1:]:
        if other > start+4*beat+1e-6:
            break
        if length == n and abs(delta-d)*(n-1) <= .002:
            return other
    return None


def signatures(x):
    """Unit length after channel standardization within the song."""
    x = x.astype("f")
    z = (x-x.mean(0))/(x.std(0)+1e-6)
    return z / np.maximum(np.linalg.norm(z, axis=1, keepdims=True), 1e-6)


def describe(start, d, n, beat, options, peaks, streams):
    lag = (options-start)/beat
    core = [lag, (options-start)/d, d+0.*lag, n+0.*lag, d/beat+0.*lag]
    for div in (1, 2, 3, 4):
        core.extend([abs(lag*div-np.rint(lag*div)), abs(options*div/beat-np.rint(options*div/beat))])
    points = options[:, None]+np.arange(n)*d
    scores = peak_support(peaks, points, min(.024, d*.45))
    audio = [scores[:, 0], scores[:, -1], scores.mean(1), scores.min(1),
             peak_support(peaks, options-d, min(.024, d*.45)),
             peak_support(peaks, options+n*d, min(.024, d*.45))]
    offsets = np.arange(-1, n+1)*d
    times = np.r_[start, options][:, None]+offsets
    for rate, x in streams:
        seg = x[np.clip(np.rint(times*rate).astype(int), 0, len(x)-1)]
        sim = np.einsum("ij,kij->ki", seg[0], seg[1:])
        inside = sim[:, 1:-1]
        audio.extend([inside.mean(1), inside.min(1), sim[:, 0], sim[:, 1], sim[:, -2], sim[:, -1]])
    return np.column_stack(core+audio), len(core)


def examples(rows, cache, stack, outer):
    inputs = peak_lists(stack, outer)
    previous = None
    for r in rows:
        song = r["id"]
        if song != previous:
            base = np.load(cache / f"{song}-base.npy")
            stems = np.load(cache / f"{song}-stems.npy")
            muq = np.load(cache / f"{song}-muq.npy")
            streams = [(100, signatures(base)), (100, signatures(stems.reshape(len(stems), -1)))]
            streams.extend((25, signatures(layer)) for layer in muq.transpose(1, 0, 2))
            previous = song
        beat = grid(100, r["bpm"])[1]*4
        t = np.array(r["times"])
        spans = [(t[i], (t[j]-t[i])/(j-i), j-i+1) for i, j in runs(t)]
        for i, (start, d, n) in enumerate(spans):
            opts = candidates(start, d, n, beat, len(base)/100)
            if not len(opts):
                continue
            x, width = describe(start, d, n, beat, opts, inputs[song], streams)
            target = next_target(spans, i, beat)
            y = abs(opts-target) <= .012 if target is not None else np.zeros(len(opts), bool)
            yield (song, r["slot"], start, n, d, target), opts, x, width, y


def run(cache, stack, out):
    rows = cases(cache)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "slot", "start", "length", "step", "target", "options",
                    "reachable", "nearest", "peak", "meter", "meter_score", "music", "music_score",
                    "meter_top3", "music_top3", "music_second", "music_third"])
        for k in range(5):
            samples = list(examples(rows, cache, stack, k))
            tr = [q for q in samples if FOLD[q[0][0]] != k]
            te = [q for q in samples if FOLD[q[0][0]] == k]
            width = tr[0][3]
            x = np.vstack([q[2] for q in tr])
            y = np.concatenate([q[-1] for q in tr])
            test = np.vstack([q[2] for q in te])
            all_p = []
            for end in (width, None):
                m = HistGradientBoostingClassifier(max_iter=65, max_leaf_nodes=12, min_samples_leaf=30,
                    learning_rate=.08, l2_regularization=2, early_stopping=False, random_state=47)
                m.fit(x[:, :end], y)
                all_p.append(m.predict_proba(test[:, :end])[:, 1])
            pos = 0
            for info, opts, x, _, label in te:
                stop = pos + len(opts)
                basic, music = (p[pos:stop] for p in all_p)
                mb = np.argsort(-basic, kind="stable")[:3]
                mm = np.argsort(-music, kind="stable")[:3]
                w.writerow([*info, len(opts), int(label.any()), opts[0], opts[x[:, width].argmax()],
                            opts[mb[0]], basic.max(), opts[mm[0]], music.max(),
                            int(label[mb].any()), int(label[mm].any()),
                            opts[mm[1]] if len(mm) > 1 else "", opts[mm[2]] if len(mm) > 2 else ""])
                pos = stop
            print("fold", k, flush=True)
    with out.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    yes = [r for r in rows if r["target"]]
    print("queries, positives, reachable", len(rows), len(yes), sum(int(r["reachable"]) for r in rows))
    for key in ("nearest", "peak", "meter", "music"):
        def correct(r):
            return bool(r["target"]) and abs(float(r[key])-float(r["target"])) <= .012
        print(key, "top1", sum(map(correct, yes)), "/", len(yes))
        if key in ("meter", "music"):
            print("top3", sum(int(r[key+"_top3"]) for r in yes), "/", len(yes))
            offered = [r for r in rows if float(r[key+"_score"]) >= .5]
            print("correct / suggested at 0.50", sum(map(correct, offered)), len(offered))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for key in ("cache", "stack", "out"):
        p.add_argument(key, type=Path)
    args = p.parse_args()
    run(args.cache, args.stack, args.out)
