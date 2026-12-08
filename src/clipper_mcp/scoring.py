"""Fuse per-second signals into one 'interest' curve and pick the top moments.

Each signal is robust-z-scored (median/MAD) so platforms with different scales are comparable,
lagging signals (chat) are shifted earlier, everything is weighted, smoothed and peak-picked.
"""
from __future__ import annotations

import numpy as np

DEFAULT_WEIGHTS = {
    "heatmap": 3.0,     # YouTube Most Replayed — literally the most re-watched seconds
    "clips": 2.5,       # community clips weighted by views
    "chat_hype": 1.6,   # laughter / shock / "CLIP IT" in chat
    "chat_rate": 1.2,   # chat messages per second
    "audio": 0.8,       # loudness spikes
}
# Seconds a signal lags behind the moment that caused it.
DEFAULT_LAG = {"chat_hype": 6, "chat_rate": 7, "clips": 0, "heatmap": 0, "audio": 0}


def moving_average(x: np.ndarray, window: int) -> np.ndarray:
    if window <= 1 or len(x) == 0:
        return x.astype(float)
    k = np.ones(window) / window
    pad = window // 2
    xp = np.pad(x.astype(float), (pad, window - 1 - pad), mode="edge")
    return np.convolve(xp, k, mode="valid")


def robust_z(x: np.ndarray) -> np.ndarray:
    x = x.astype(float)
    if len(x) == 0:
        return x
    med = np.median(x)
    mad = np.median(np.abs(x - med))
    scale = 1.4826 * mad
    if scale < 1e-9:
        scale = np.std(x)
    if scale < 1e-9:
        return np.zeros_like(x)
    z = np.maximum((x - med) / scale, -3.0)
    # Soft-compress big values: keeps their order but stops one signal from drowning the others.
    big = z > 3
    z[big] = 3 + 3 * np.log1p((z[big] - 3) / 3)
    return z


def shift_earlier(x: np.ndarray, seconds: int) -> np.ndarray:
    if seconds <= 0:
        return x
    return np.concatenate([x[seconds:], np.full(seconds, x[-1] if len(x) else 0.0)])


def fuse(signals: dict[str, np.ndarray], weights: dict[str, float] | None = None,
         smooth: int = 5) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    used = {k: v for k, v in signals.items() if k in weights and len(v) and np.ptp(v) > 0}
    if not used:
        n = max((len(v) for v in signals.values()), default=0)
        return np.zeros(n), {}
    n = max(len(v) for v in used.values())
    parts: dict[str, np.ndarray] = {}
    total_w = sum(weights[k] for k in used)
    fused = np.zeros(n)
    for name, series in used.items():
        s = np.zeros(n)
        s[: len(series)] = series
        s = moving_average(s, 3 if name.startswith("chat") else 1)
        s = shift_earlier(s, DEFAULT_LAG.get(name, 0))
        z = robust_z(s)
        parts[name] = z
        fused += weights[name] / total_w * z
    return moving_average(fused, smooth), parts


def pick_peaks(curve: np.ndarray, top_n: int, min_gap: int, edge_skip: int = 0) -> list[int]:
    c = curve.copy().astype(float)
    if edge_skip:
        c[:edge_skip] = -np.inf
    peaks: list[int] = []
    for _ in range(top_n):
        if not np.isfinite(c).any():
            break
        i = int(np.nanargmax(c))
        if not np.isfinite(c[i]) or c[i] <= 0:
            break
        peaks.append(i)
        c[max(0, i - min_gap): i + min_gap + 1] = -np.inf
    return peaks


def rank_moments(signals: dict[str, np.ndarray], duration: float, top_n: int = 8,
                 clip_seconds: int = 45, min_gap: int = 90, lead_ratio: float = 0.65,
                 weights: dict[str, float] | None = None, skip_intro: int = 0) -> list[dict]:
    curve, parts = fuse(signals, weights)
    if len(curve) == 0 or not parts:
        return []
    n = len(curve)
    peaks = pick_peaks(curve, top_n, min_gap, edge_skip=skip_intro)
    best = float(curve[peaks[0]]) if peaks else 1.0
    out = []
    for rank, p in enumerate(peaks, 1):
        start = max(0, int(round(p - lead_ratio * clip_seconds)))
        end = min(int(duration or n), start + clip_seconds)
        start = max(0, end - clip_seconds)
        # how long the curve stays "hot" around the peak (useful for deciding clip length)
        half = curve[p] / 2
        a = p
        while a > 0 and curve[a - 1] > half and p - a < 180:
            a -= 1
        b = p
        while b < n - 1 and curve[b + 1] > half and b - p < 180:
            b += 1
        out.append(
            {
                "rank": rank,
                "peak": p,
                "start": start,
                "end": end,
                "hot_zone": [a, b],
                "score": round(float(curve[p]), 3),
                "relative": round(float(curve[p]) / best, 3) if best > 0 else 0,
                "signals": {k: round(float(v[p]), 2) for k, v in parts.items()},
            }
        )
    return out
