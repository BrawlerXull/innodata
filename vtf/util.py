"""Small shared helpers: seeding, hashing, image utilities, fonts."""
from __future__ import annotations

import hashlib
import json
import os
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageFont


def derive_seed(*parts) -> int:
    """Stable 63-bit seed from any parts (independent of PYTHONHASHSEED)."""
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(h[:8], "big") & ((1 << 63) - 1)


def pixel_sha256(path: str | os.PathLike) -> str:
    """SHA-256 of the decoded pixels (size + RGBA bytes), independent of how the PNG was compressed.

    PNG compressors (zlib, zlib-ng) may pack the same pixels differently on different CPUs, so file hashes are
    compared on one platform and pixel hashes across platforms.
    """
    from PIL import Image

    with Image.open(path) as im:
        rgba = im.convert("RGBA")
        return hashlib.sha256(f"{rgba.size}".encode() + rgba.tobytes()).hexdigest()


def sha256_file(path: str | os.PathLike) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rgb(path: str | os.PathLike) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB")).astype(np.int16)


def dhash(path: str | os.PathLike, size: int = 8) -> int:
    """Difference hash: 64-bit perceptual fingerprint used for near-duplicate detection."""
    with Image.open(path) as im:
        g = im.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


@cache
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """DejaVu ships with matplotlib, so every machine draws the same glyphs.

    The layout engine is pinned to Pillow's basic one: where libraqm is installed (most Linux systems) Pillow would
    otherwise switch to Raqm, which places glyphs differently, and the same seed would give different pixels.
    """
    import matplotlib

    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    path = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / name
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)


def write_jsonl(path: str | os.PathLike, rows) -> None:
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def read_results(path: str | os.PathLike) -> list[dict]:
    """Model results that were actually answered. Rows with an `error` (e.g. a rate-limited call) are not
    model answers, so they are left out of every accuracy figure rather than counted as wrong."""
    return [r for r in read_jsonl(path) if r.get("error") is None]


def read_jsonl(path: str | os.PathLike) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]
