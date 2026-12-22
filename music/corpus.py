"""Frozen, local-only music study. Keep audio and feature caches outside version control."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDS = json.loads((HERE / "cohort.json").read_text())
FOLD = {song: i for i, group in enumerate(FOLDS) for song in group}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def cases(cache):
    sealed = json.loads((HERE.parent / "protocols/v7-split.json").read_text(encoding="utf8"))["sealed"]
    rows = json.loads((cache / "cases.json").read_text(encoding="utf8"))
    keys = {(r["id"], r["slot"]) for r in rows}
    if (len(FOLDS) != 5 or sum(map(len, FOLDS)) != len(FOLD) or len(FOLD) != 34
            or set(FOLD).intersection(sealed) or {i for i, s in keys} != set(FOLD)
            or len(rows) != 38 or len(keys) != 38 or any(s not in (5, 6) for i, s in keys)
            or sum(len(r["times"]) for r in rows) != 31327):
        raise ValueError("wrong development set")
    seen = {}
    for r in rows:
        name = r["folder"]
        if not name.startswith(r["id"] + " ") or "/" in name or "\\" in name:
            raise ValueError("unexpected folder")
        if seen.setdefault(r["id"], (name, r["bpm"])) != (name, r["bpm"]):
            raise ValueError("inconsistent song metadata")
    return rows
