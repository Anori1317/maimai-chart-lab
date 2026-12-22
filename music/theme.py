"""One known theme as a diagnostic. Audio-only retrieval given a seed, not boundary detection."""
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d

from pairs import grid, sample


def similarities(x, start, width):
    """Cosine of corresponding standardized subsequences, after window centering."""
    x = np.asarray(x, dtype=np.float64)
    x = (x - x.mean(0)) / (x.std(0) + 1e-6)
    ref = x[start:start+width]
    ref = ref - ref.mean(0)
    size = len(x) - width + 1
    sq = np.r_[0., np.cumsum(np.sum(x*x, axis=1))]
    cs = np.cumsum(np.vstack([np.zeros(x.shape[1]), x]), axis=0)
    norm2 = sq[width:] - sq[:-width] - np.sum((cs[width:] - cs[:-width])**2, 1)/width
    dots = sum(x[j:j+size] @ v for j, v in enumerate(ref))
    score = dots / np.maximum(np.sqrt(np.maximum(0., norm2)) * np.linalg.norm(ref), 1e-9)
    score[abs(np.arange(size) - start) < width] = -np.inf
    return score


def main(cache):
    a = np.load(cache / "011379-base.npy")
    x = np.load(cache / "011379-muq.npy")
    t = grid(len(a), 199)
    local = sample(uniform_filter1d(a, int(1500/199*.75), axis=0), np.rint(t*100).astype(int))
    deep = sample(x, np.rint(t*25).astype(int))
    start, expected = 80, 1160  # 6.030 and 87.437 seconds
    for width in (32, 64, 96):
        old = similarities(local, start, width)
        avg = np.mean([similarities(layer, start, width) for layer in deep.transpose(1, 0, 2)], 0)
        for key, score in [("base", old), ("muq", avg)]:
            print(key, width//4, "beats", "top_s", round(t[score.argmax()], 3),
                  "target_rank", 1 + int((score > score[expected]).sum()))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
