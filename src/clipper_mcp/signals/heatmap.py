"""YouTube 'Most Replayed' heatmap → per-second series (0..1, higher = rewatched more)."""
from __future__ import annotations

import numpy as np


def heatmap_series(heatmap: list[dict], n: int) -> np.ndarray:
    s = np.zeros(n, dtype=float)
    for seg in heatmap:
        a = int(max(0, np.floor(seg.get("start_time", 0))))
        b = int(min(n, np.ceil(seg.get("end_time", 0))))
        if b > a:
            s[a:b] = np.maximum(s[a:b], float(seg.get("value", 0)))
    return s
