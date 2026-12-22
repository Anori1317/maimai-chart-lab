"""Offline extraction. Never loads timestamps as features or saves separated waveforms."""
import argparse
import json
from fractions import Fraction
from pathlib import Path
import subprocess
import time

import numpy as np

from corpus import cases, digest


def decode(path, rate, channels=1):
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                                   "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"])
    return np.frombuffer(raw, "<f4").copy().reshape(-1, channels).T.squeeze()


def bands(x):
    """Same 10 ms features as the earlier 16 kHz study, bounded FFT memory."""
    x = x / (np.std(x) + 1e-7)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, 256), 512)[::160]
    amp = np.abs(np.fft.rfft(frames * np.hanning(512).astype("f"), axis=1)).astype("f")
    log = np.log1p(amp)
    flux = np.maximum(log - np.roll(log, 2, 0), 0)
    flux[:2] = 0
    edges = [1, 5, 10, 20, 40, 80, 155, 257]

    def grouped(f):
        return np.stack([f[:, i:j].mean(1) for i, j in zip(edges, edges[1:])], 1)

    return np.c_[grouped(flux), grouped(log), flux[:, 1:].mean(1), log[:, 1:].mean(1)].astype("f")


def check(path, sha):
    if digest(path) != sha:
        raise ValueError(f"unexpected file {path}")


def encoder(folder, device):
    import torch
    from muq import MuQ

    check(folder / "config.json", "237335ee27d8fb951ce778701a12a79e06c51ae636dd786f97e45f51ce532543")
    check(folder / "model.safetensors", "273febab2be02872c37d2c37e48a9d6c52c1c9392f3eeeabd498efa281ccb7a6")
    net = MuQ.from_pretrained(str(folder)).eval().to(device)

    @torch.inference_mode()
    def extract(path):
        # 12 s windows with a 2 s overlap on either side of each 8 s core.
        x = decode(path, 24000)
        frames = (len(x) + 959) // 960
        pad = 50
        step = 200
        buf = np.pad(x, (pad * 960, (pad + step) * 960))
        pieces = []
        for start in range(0, frames, step):
            segment = buf[start * 960:(start + step + 2 * pad) * 960]
            out = net(torch.from_numpy(segment[None]).to(device)).hidden_states
            block = torch.stack([out[j][0, pad:pad + step] for j in (3, 6, 12)], dim=1)
            pieces.append(block.cpu().numpy().astype("f2"))
        return np.concatenate(pieces)[:frames]

    return extract


def separator(path, device):
    import torch
    from demucs.apply import apply_model
    from demucs.htdemucs import HTDemucs
    from demucs.states import load_model
    from scipy.signal import resample_poly

    check(path, "8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4")
    allowed = [HTDemucs, Fraction, np.dtype, np.dtypes.Float64DType, np.dtypes.Float32DType,
               (np._core.multiarray.scalar, "numpy.core.multiarray.scalar")]
    with torch.serialization.safe_globals(allowed):
        pkg = torch.load(path, map_location="cpu", weights_only=True)
    model = load_model(pkg).eval().to(device)
    if list(model.sources) != ["drums", "bass", "other", "vocals"] or model.samplerate != 44100:
        raise ValueError("wrong separation model")

    @torch.inference_mode()
    def extract(path):
        wave = torch.from_numpy(decode(path, 44100, 2))
        ref = wave.mean(0)
        x = (wave - ref.mean()) / ref.std().clamp_min(1e-7)
        out = apply_model(model, x[None], device=device, shifts=0, split=True, overlap=.25)[0]
        mono = out.mean(1).cpu().numpy()
        feats = []
        for stem in mono:
            y = resample_poly(stem, 160, 441)
            # Keep a common amplitude reference, even for quiet sources.
            env = np.sqrt(np.mean(np.pad(y, (0, 160 - len(y) % 160)).reshape(-1, 160)**2, axis=1))
            feats.append(np.c_[bands(y)[:, [0, 2, 4, 6, 14, 15]], np.log1p(env * 100)])
        return np.stack(feats, axis=1)

    return extract


def dsh(path):
    """Optional external local engine. The two functions are from dsh-sheet-music."""
    try:
        import sheet_engine as engine
    except ModuleNotFoundError as exc:
        if exc.name != "sheet_engine":
            raise
        # Equivalent DSP settings for machines without the DSH plugin.
        import librosa
        x = decode(path, 22050)
        h, _ = librosa.effects.hpss(x, kernel_size=31, margin=(1., 5.))
        return np.column_stack([librosa.onset.onset_strength(
            y=y, sr=22050, hop_length=512, aggregate=np.median) for y in (x, h, x-h)])
    if (engine.SR, engine.HOP) != (22050, 512):
        raise ValueError("DSH frame rate changed")
    x = decode(path, engine.SR)
    harmonic = engine.harmonic_component(x)
    return np.column_stack([engine.onset_env(w) for w in (x, harmonic, x - harmonic)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("charts", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("kind", choices=["base", "muq", "stems", "dsh"])
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()
    unique = {r["id"]: r["folder"] for r in cases(args.cache)}
    seen = {}
    files = {}
    for k, folder in unique.items():
        path = args.charts / folder / "track.mp3"
        sha = digest(path)
        if sha in seen:
            raise ValueError("duplicate audio across song IDs")
        seen[sha] = k
        files[k] = path
    manifest = args.cache / "sources.json"
    if manifest.exists() and json.loads(manifest.read_text()) != seen:
        raise ValueError("source changed, use a fresh directory")
    if not manifest.exists():
        manifest.write_text(json.dumps(seen))
    if args.kind == "muq":
        extract = encoder(args.weights, args.device)
    elif args.kind == "stems":
        extract = separator(args.weights, args.device)
    elif args.kind == "dsh":
        extract = dsh
    else:
        def extract(path):
            return bands(decode(path, 16000))
    for i, (k, path) in enumerate(files.items()):
        dst = args.cache / f"{k}-{args.kind}.npy"
        if dst.exists():
            continue
        t = time.perf_counter()
        x = extract(path)
        if not len(x) or not np.isfinite(x).all():
            raise ValueError(f"invalid features {k}")
        tmp = dst.with_suffix(".tmp.npy")
        np.save(tmp, x)
        tmp.replace(dst)
        print(i + 1, k, x.shape, round(time.perf_counter() - t, 2), flush=True)


if __name__ == "__main__":
    main()
