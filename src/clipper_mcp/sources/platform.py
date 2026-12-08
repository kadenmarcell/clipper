from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse


def detect_platform(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host.endswith("youtube.com") or host == "youtu.be":
        return "youtube"
    if host.endswith("twitch.tv"):
        return "twitch"
    if host.endswith("kick.com"):
        return "kick"
    return "other"


def twitch_vod_id(url: str) -> str | None:
    m = re.search(r"twitch\.tv/(?:[^/]+/)?videos?/(\d+)", url)
    return m.group(1) if m else None


def kick_vod_id(url: str) -> str | None:
    m = re.search(r"kick\.com/(?:[^/]+/)?videos?/([0-9a-fA-F-]{36})", url)
    return m.group(1) if m else None


def youtube_id(url: str) -> str | None:
    p = urlparse(url)
    if p.hostname == "youtu.be":
        return p.path.strip("/") or None
    if "/shorts/" in p.path or "/live/" in p.path:
        return p.path.rstrip("/").split("/")[-1]
    return (parse_qs(p.query).get("v") or [None])[0]


def fmt_ts(seconds: float) -> str:
    s = int(max(0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def timestamp_url(url: str, platform: str, seconds: float) -> str:
    """Link that opens the source at a moment, for quick manual preview."""
    s = int(max(0, seconds))
    base = url.split("#")[0]
    if platform == "youtube":
        vid = youtube_id(url)
        return f"https://www.youtube.com/watch?v={vid}&t={s}s" if vid else base
    if platform == "twitch":
        h, rem = divmod(s, 3600)
        m, sec = divmod(rem, 60)
        sep = "&" if "?" in base else "?"
        return f"{base}{sep}t={h}h{m}m{sec}s"
    if platform == "kick":
        sep = "&" if "?" in base else "?"
        return f"{base}{sep}t={s}"
    return base
