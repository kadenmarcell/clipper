"""Twitch Helix API: community clips for a VOD (view counts + where in the VOD they start).

Needs a free Twitch developer app: https://dev.twitch.tv/console/apps
Set TWITCH_CLIENT_ID and TWITCH_CLIENT_SECRET in your environment.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import httpx

HELIX = "https://api.twitch.tv/helix"


def have_credentials() -> bool:
    return bool(os.environ.get("TWITCH_CLIENT_ID") and os.environ.get("TWITCH_CLIENT_SECRET"))


def _token(client: httpx.Client) -> str:
    r = client.post(
        "https://id.twitch.tv/oauth2/token",
        params={
            "client_id": os.environ["TWITCH_CLIENT_ID"],
            "client_secret": os.environ["TWITCH_CLIENT_SECRET"],
            "grant_type": "client_credentials",
        },
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _parse_duration(s: str) -> int:
    """Helix durations look like '3h8m33s'."""
    total, num = 0, ""
    for ch in s:
        if ch.isdigit():
            num += ch
        else:
            total += int(num or 0) * {"h": 3600, "m": 60, "s": 1}.get(ch, 0)
            num = ""
    return total


def vod_clips(vod_id: str, max_pages: int = 20) -> list[dict]:
    """Return clips cut from this VOD: [{offset, duration, views, title, url}]."""
    with httpx.Client(timeout=30) as client:
        token = _token(client)
        headers = {"Client-Id": os.environ["TWITCH_CLIENT_ID"], "Authorization": f"Bearer {token}"}
        r = client.get(f"{HELIX}/videos", params={"id": vod_id}, headers=headers)
        r.raise_for_status()
        videos = r.json().get("data") or []
        if not videos:
            return []
        v = videos[0]
        created = datetime.fromisoformat(v["created_at"].replace("Z", "+00:00"))
        length = _parse_duration(v.get("duration", "0s"))
        params = {
            "broadcaster_id": v["user_id"],
            "started_at": (created - timedelta(minutes=5)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "ended_at": (created + timedelta(seconds=length + 3600)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "first": 100,
        }
        clips: list[dict] = []
        for _ in range(max_pages):
            r = client.get(f"{HELIX}/clips", params=params, headers=headers)
            r.raise_for_status()
            body = r.json()
            for c in body.get("data") or []:
                if c.get("video_id") == vod_id and c.get("vod_offset") is not None:
                    clips.append(
                        {
                            "offset": float(c["vod_offset"]),
                            "duration": float(c.get("duration") or 30),
                            "views": int(c.get("view_count") or 0),
                            "title": c.get("title"),
                            "url": c.get("url"),
                        }
                    )
            cursor = (body.get("pagination") or {}).get("cursor")
            if not cursor:
                break
            params["after"] = cursor
        return clips
