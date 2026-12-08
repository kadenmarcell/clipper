"""Chat replay → message-rate and hype series.

Chat reacts a few seconds *after* something happens; the scorer shifts these series earlier.
"""
from __future__ import annotations

import re
from typing import Iterable

import numpy as np

# Tokens that signal a clip-worthy moment. Matched as whole words, case-insensitive.
HYPE_TOKENS = {
    # laughter
    "kekw", "lul", "lmao", "lmfao", "lol", "omegalul", "icant", "pepelaugh", "xd", "😂", "🤣", "💀", "dead", "dying",
    # shock / hype
    "omg", "wtf", "pog", "poggers", "pogchamp", "pogu", "holy", "insane", "clip", "clipit", "clipped", "w", "ww", "www",
    "monkas", "wow", "noway", "bro", "😱", "🔥", "goat", "huge", "nah",
    # fails / cringe
    "l", "ll", "f", "rip", "cringe", "aware", "sadge", "oof",
}
_WORD = re.compile(r"[\w']+|[\U0001F300-\U0001FAFF]", re.UNICODE)


def hype_score(text: str) -> float:
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return 0.0
    hits = sum(1 for w in words if w in HYPE_TOKENS)
    # "CLIP IT", all caps, and repeated letters ("LMAOOOO") count extra
    bonus = 0.0
    low = text.lower()
    if "clip" in low:
        bonus += 1.0
    letters = [c for c in text if c.isalpha()]
    if len(letters) >= 4 and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        bonus += 0.5
    if re.search(r"(.)\1{3,}", low):
        bonus += 0.5
    return min(3.0, hits + bonus)


def chat_series(messages: Iterable[dict], n: int) -> tuple[np.ndarray, np.ndarray]:
    rate = np.zeros(n, dtype=float)
    hype = np.zeros(n, dtype=float)
    for m in messages:
        t = int(m.get("time", -1))
        if 0 <= t < n:
            rate[t] += 1
            hype[t] += hype_score(m.get("text", ""))
    return rate, hype


def fetch_chat_replay(url: str, max_messages: int = 400_000) -> list[dict]:
    """YouTube (stream replays) and Twitch VOD chat via chat-downloader. Returns [{time, text}]."""
    from chat_downloader import ChatDownloader

    out: list[dict] = []
    chat = ChatDownloader().get_chat(url, message_groups=["messages"])
    for i, m in enumerate(chat):
        if i >= max_messages:
            break
        t = m.get("time_in_seconds")
        if t is None:
            continue
        out.append({"time": float(t), "text": m.get("message") or ""})
    return out
