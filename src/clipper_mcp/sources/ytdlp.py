"""yt-dlp wrapper: metadata (incl. YouTube 'Most Replayed' heatmap), section and audio downloads.

yt-dlp has extractors for YouTube, Twitch VODs and Kick VODs, so one wrapper covers all three.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yt_dlp
from yt_dlp.utils import download_range_func


def _base_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {"quiet": True, "no_warnings": True, "noprogress": True}
    # Optional: use your browser's login cookies if YouTube asks you to "confirm you're not a bot".
    browser = os.environ.get("CLIPPER_COOKIES_FROM_BROWSER")
    if browser:
        opts["cookiesfrombrowser"] = (browser,)
    cookie_file = os.environ.get("CLIPPER_COOKIES_FILE")
    if cookie_file:
        opts["cookiefile"] = cookie_file
    return opts


def fetch_info(url: str) -> dict:
    with yt_dlp.YoutubeDL({**_base_opts(), "skip_download": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader") or info.get("creator"),
        "channel_id": info.get("channel_id") or info.get("uploader_id"),
        "duration": info.get("duration"),
        "view_count": info.get("view_count"),
        "upload_date": info.get("upload_date"),
        "timestamp": info.get("timestamp") or info.get("release_timestamp"),
        "was_live": bool(info.get("was_live") or info.get("live_status") == "was_live"),
        "heatmap": info.get("heatmap") or [],
        "chapters": [
            {"start": c.get("start_time"), "end": c.get("end_time"), "title": c.get("title")}
            for c in (info.get("chapters") or [])
        ],
        "webpage_url": info.get("webpage_url") or url,
        "extractor": info.get("extractor_key"),
    }


def download_section(url: str, start: float, end: float, out_path: Path, max_height: int = 1080) -> Path:
    """Download only [start, end] seconds of the video (not the whole VOD)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    stem = out_path.with_suffix("")
    opts = {
        **_base_opts(),
        "format": f"bv*[height<={max_height}]+ba/b[height<={max_height}]/bv*+ba/b",
        "format_sort": ["res", "fps", "vcodec:h264", "acodec:aac"],
        "merge_output_format": "mp4",
        "download_ranges": download_range_func(None, [(max(0.0, start), end)]),
        "force_keyframes_at_cuts": True,
        "outtmpl": str(stem) + ".%(ext)s",
        "overwrites": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    for ext in ("mp4", "mkv", "webm"):
        p = stem.with_suffix("." + ext)
        if p.exists():
            return p
    raise RuntimeError("yt-dlp finished but no output file was found")


def download_audio(url: str, out_dir: Path) -> Path:
    """Download the lowest-bitrate audio track of the whole video (for loudness analysis)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    opts = {
        **_base_opts(),
        "format": "worstaudio[acodec!=none]/bestaudio/worst",
        "outtmpl": str(out_dir / "audio.%(ext)s"),
        "overwrites": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return Path(ydl.prepare_filename(info))


def recent_videos(channel_url: str, limit: int = 10) -> list[dict]:
    """List a channel's latest uploads/VODs without downloading (flat extraction)."""
    opts = {**_base_opts(), "skip_download": True, "extract_flat": "in_playlist", "playlistend": limit}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(channel_url, download=False)
    out = []
    for e in (info.get("entries") or [])[:limit]:
        if not e:
            continue
        out.append({
            "title": e.get("title"),
            "url": e.get("url") or e.get("webpage_url"),
            "duration": e.get("duration"),
            "views": e.get("view_count"),
            "upload_date": e.get("upload_date"),
            "timestamp": e.get("timestamp"),
        })
    return out
