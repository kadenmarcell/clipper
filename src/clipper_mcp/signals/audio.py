"""Audio loudness per second (dB). Screams, laughter and hype music stand out as spikes."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

SR = 8000


def loudness_series(media: Path, n: int | None = None) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
    )
    pcm = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    secs = len(pcm) // SR
    if secs == 0:
        return np.zeros(n or 0)
    frames = pcm[: secs * SR].reshape(secs, SR)
    rms = np.sqrt(np.mean(frames**2, axis=1) + 1e-10)
    db = 20 * np.log10(rms)
    db = np.maximum(db, -60.0)
    if n is not None:
        out = np.full(n, -60.0)
        out[: min(n, secs)] = db[:n]
        return out
    return db
