"""Kick (best effort). Kick has no official public VOD/chat API; these unofficial endpoints
change and are often behind Cloudflare. Everything here fails soft: callers fall back to
audio + other signals.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import httpx

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def _client() -> httpx.Client:
    return httpx.Client(timeout=20, headers={"User-Agent": UA, "Accept": "application/json"}, follow_redirects=True)


def _parse_time(s: str) -> datetime:
    s = s.replace("Z", "+00:00")
    if "T" not in s:
        s = s.replace(" ", "T")
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=datetime.now().astimezone().tzinfo)


def vod_meta(vod_uuid: str) -> dict | None:
    with _client() as c:
        r = c.get(f"https://kick.com/api/v1/video/{vod_uuid}")
        if r.status_code != 200:
            return None
        d = r.json()
    ls = d.get("livestream") or {}
    ch = ls.get("channel") or {}
    return {
        "livestream_id": ls.get("id") or d.get("live_stream_id"),
        "channel_id": ch.get("id"),
        "channel_slug": ch.get("slug"),
        "start_time": ls.get("start_time") or ls.get("created_at"),
        "duration": (ls.get("duration") or 0) / 1000 if (ls.get("duration") or 0) > 100000 else ls.get("duration"),
    }


def chat_replay(meta: dict, duration: float, step_seconds: int = 5, max_requests: int = 5000) -> list[dict]:
    """Walk the chat history endpoint in small windows. Returns [{time, text}]."""
    if not (meta.get("channel_id") and meta.get("start_time")):
        return []
    start = _parse_time(meta["start_time"])
    out: list[dict] = []
    seen: set = set()
    t, requests = 0.0, 0
    with _client() as c:
        while t < duration and requests < max_requests:
            ts = (start + timedelta(seconds=t)).isoformat().replace("+00:00", "Z")
            r = c.get(f"https://kick.com/api/v2/channels/{meta['channel_id']}/messages", params={"start_time": ts})
            requests += 1
            if r.status_code != 200:
                if requests < 3:
                    return []  # blocked — give up quickly
                t += step_seconds
                continue
            msgs = ((r.json() or {}).get("data") or {}).get("messages") or []
            for m in msgs:
                if m.get("id") in seen:
                    continue
                seen.add(m.get("id"))
                try:
                    rel = (_parse_time(m["created_at"]) - start).total_seconds()
                except Exception:
                    continue
                if 0 <= rel <= duration:
                    out.append({"time": rel, "text": m.get("content") or ""})
            t += step_seconds
    return out


def vod_clips(meta: dict, max_pages: int = 10) -> list[dict]:
    """Clips made during this livestream. Offsets are approximate (clip creation time - length)."""
    slug, ls_id = meta.get("channel_slug"), meta.get("livestream_id")
    if not (slug and ls_id and meta.get("start_time")):
        return []
    start = _parse_time(meta["start_time"])
    clips: list[dict] = []
    cursor = None
    with _client() as c:
        for _ in range(max_pages):
            params = {"sort": "view", "time": "all"}
            if cursor:
                params["cursor"] = cursor
            r = c.get(f"https://kick.com/api/v2/channels/{slug}/clips", params=params)
            if r.status_code != 200:
                break
            body = r.json() or {}
            for cl in body.get("clips") or []:
                if str(cl.get("livestream_id")) != str(ls_id):
                    continue
                dur = float(cl.get("duration") or 30)
                try:
                    end_rel = (_parse_time(cl["created_at"]) - start).total_seconds()
                except Exception:
                    continue
                clips.append(
                    {
                        "offset": max(0.0, end_rel - dur),
                        "duration": dur,
                        "views": int(cl.get("view_count") or cl.get("views") or 0),
                        "title": cl.get("title"),
                        "url": cl.get("clip_url") or cl.get("video_url"),
                        "approximate": True,
                    }
                )
            cursor = body.get("nextCursor")
            if not cursor:
                break
    return clips
