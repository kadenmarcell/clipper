"""Existing community clips → series. Many viewers clipping (and watching) a moment is the
strongest 'this was the best part' signal a stream has."""
from __future__ import annotations

import math

import numpy as np


def clips_series(clips: list[dict], n: int) -> np.ndarray:
    s = np.zeros(n, dtype=float)
    for c in clips:
        a = int(max(0, c.get("offset", 0)))
        b = int(min(n, a + max(5, c.get("duration", 30))))
        if b > a:
            s[a:b] += 1.0 + math.log1p(c.get("views", 0))
    return s
