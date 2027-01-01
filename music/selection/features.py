"""Audio features and time grid for local, user-supplied arrays."""
from pathlib import Path
import sys
import numpy as np
import torch
import torch.nn.functional as F
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from extract import bands as base_bands

def med(x, n):
    return F.pad(x[None], (n // 2, n // 2), mode='replicate')[0].unfold(-1, n, 1).median(-1).values

def bands(x, n):
    y = torch.stft(x, n, hop_length=160, window=torch.hann_window(n, device=x.device), return_complex=True).abs().T
    f = torch.arange(n // 2 + 1, device=x.device) * 16000 / n
    edges = torch.logspace(np.log10(50), np.log10(7950), 13, device=x.device)
    b = ((f[:, None] >= edges[:-1]) & (f[:, None] < edges[1:])).float()
    b = b / b.sum(0).clamp_min(1)
    harm = med(y.T, 13).T
    perc = med(y, 9)
    mask = harm.square() / (harm.square() + perc.square() + 1e-06)
    a = torch.log1p(y)
    h = torch.log1p(y * mask)
    p = torch.log1p(y * (1 - mask))

    def flux(w, d=2):
        z = (w[d:] - w[:-d]).relu()
        return F.pad(z, (0, 0, d // 2, d - d // 2))
    top = F.max_pool1d(h.unsqueeze(1), 3, 1, 1)[:, 0]
    novelty = F.pad((h[4:] - top[:-4]).relu(), (0, 0, 2, 2))
    return torch.cat([w @ b for w in (a, flux(a), h, flux(h), flux(p), novelty)] + [novelty.topk(6, dim=1).values.mean(1, keepdim=True)], 1)

def novelty(wave):
    x = torch.as_tensor(wave, device=DEVICE)
    n = 1024
    v = torch.stft(x, n, hop_length=160, window=torch.hann_window(n, device='cuda'), return_complex=True).abs().transpose(1, 2)
    f = torch.arange(513, device='cuda') * 16000 / n
    edges = torch.logspace(np.log10(50), np.log10(7950), 13, device='cuda')
    b = ((f[:, None] >= edges[:-1]) & (f[:, None] < edges[1:])).float()
    b = b / b.sum(0).clamp_min(1)
    v = torch.log1p(v)
    delta = (v[:, 2:] - v[:, :-2]).relu() @ b
    q = torch.cat([delta[:, :1], delta, delta[:, -1:]], 1).transpose(0, 1).reshape(-1, 36)
    q = ((q - q.mean(0)) / (q.std(0) + 0.0001)).clamp(-4, 6)
    return q.cpu().numpy().astype('float16')
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'

def features(song, stems=False):
    wave = song['wave'].astype('f')
    assert wave.ndim == 1 and len(wave) >= 16000 and np.isfinite(wave).all()
    raw = torch.tensor(wave, device=DEVICE)
    h = bands(raw / (raw.std() + 1e-06), 1024)
    feat = torch.cat([torch.tensor(base_bands(wave), device=DEVICE), h], 1)
    spec = ((feat - feat.mean(0)) / (feat.std(0) + 0.0001)).clamp(-4, 6).cpu().numpy().astype('float16').astype('f')
    level = float(song['level'])
    duration = len(wave) / 16
    blocks = []
    changes = song['clock']
    assert changes.shape[1] == 2 and changes[0, 0] == 0 and np.all(np.diff(changes[:, 0]) > 0) and (changes[-1, 0] < duration) and np.all(changes[:, 1] > 0) and np.isfinite(changes).all()
    for (start, bpm), stop in zip(changes, np.r_[changes[1:, 0], duration]):
        blocks.append((start, stop, bpm, start))
    g = []
    last = -1000
    for a, b, speed, phase in blocks:
        step = 5000 / speed
        i = np.arange(int(np.ceil((a - phase) / step - 1e-07)), int(np.ceil((b - phase) / step - 1e-07)))
        t = i * step + phase
        mask = (t - last > 10) & (t >= 0) & (t < duration - 15)
        if not mask.any():
            continue
        g.append(np.column_stack((t[mask], i[mask], np.full(mask.sum(), speed))))
        last = t[mask][-1]
    t, u, speed = np.vstack(g).T
    assert np.all(np.diff(t) > 0)
    frame = np.rint(t / 10).astype(int).clip(0, len(spec) - 1)
    flux = [0, 1, 2, 3, 4, 5, 6, 14, *range(28, 40), *range(52, 89)]
    q = spec[:, flux]
    offsets = [q[(frame + d).clip(0, len(q) - 1)] for d in (-1, 1, 2)]
    pos = np.column_stack([u % d == 0 for d in (2, 3, 4, 6, 12, 24, 48)] + [(speed - 155) / 55, np.full(len(t), level - 13)])
    x = np.column_stack([spec[frame], *offsets, pos]).astype('f')
    if stems:
        sep = song['stems'].astype('f')
        assert sep.shape == (3, len(wave)) and np.isfinite(sep).all()
        q = novelty(sep).astype('f')
        extra = np.maximum.reduce([q[(frame + i).clip(0, len(q) - 1)] for i in [-1, 0, 1]])
        x = np.column_stack([x, extra])
    return (x, t, speed)
