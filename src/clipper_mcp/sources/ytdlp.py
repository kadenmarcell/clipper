"""yt-dlp wrapper: metadata (incl. YouTube 'Most Replayed' heatmap), section and audio downloads.

yt-dlp has extractors for YouTube, Twitch VODs and Kick VODs, so one wrapper covers all three.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import yt_dlp
from yt_dlp.utils import download_range_func


def js_runtimes() -> dict[str, dict]:
    """JavaScript runtimes yt-dlp can use to unlock YouTube formats.

    The plugin ships Deno as a Python package, so this normally works with nothing extra installed.
    """
    rt: dict[str, dict] = {}
    try:
        import deno  # PyPI package with the official Deno binary

        path = deno.find_deno_bin()
        if path and Path(path).exists():
            rt["deno"] = {"path": str(path)}
    except Exception:  # noqa: BLE001
        pass
    if "deno" not in rt and shutil.which("deno"):
        rt["deno"] = {"path": shutil.which("deno")}
    for name, exe in (("node", "node"), ("bun", "bun"), ("quickjs", "qjs")):
        path = shutil.which(exe)
        if path:
            rt[name] = {"path": path}
    return rt


def _base_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {"quiet": True, "no_warnings": True, "noprogress": True}
    runtimes = js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes
    ffmpeg_dir = os.environ.get("CLIPPER_FFMPEG_DIR")
    if ffmpeg_dir:
        opts["ffmpeg_location"] = ffmpeg_dir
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


FORMAT_ATTEMPTS = (
    "bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b",
    "bv*+ba/b",
    "b",
)


def download_section(url: str, start: float, end: float, out_path: Path, max_height: int = 1080) -> Path:
    """Download only [start, end] seconds of the video (not the whole VOD).

    Tries progressively looser format choices before giving up, and raises the last yt-dlp error.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    stem = out_path.with_suffix("")
    last_error: Exception | None = None
    for i, fmt in enumerate(FORMAT_ATTEMPTS):
        opts = {
            **_base_opts(),
            "format": fmt.format(h=max_height),
            "merge_output_format": "mp4",
            "download_ranges": download_range_func(None, [(max(0.0, start), end)]),
            "force_keyframes_at_cuts": True,
            "outtmpl": str(stem) + ".%(ext)s",
            "overwrites": True,
        }
        if i == 0:
            opts["format_sort"] = ["res", "fps", "vcodec:h264", "acodec:aac"]
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
        except Exception as e:  # noqa: BLE001
            last_error = e
            continue
        for ext in ("mp4", "mkv", "webm"):
            p = stem.with_suffix("." + ext)
            if p.exists() and p.stat().st_size > 0:
                return p
        last_error = RuntimeError("yt-dlp finished but no output file was found")
    raise last_error or RuntimeError("download failed")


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


# ---------------------------------------------------------------- YouTube captions
def _pick_caption_track(info: dict, langs: tuple[str, ...]) -> tuple[str, dict] | None:
    """Prefer the original-language auto captions (word timed), then manual subtitles."""
    auto = info.get("automatic_captions") or {}
    subs = info.get("subtitles") or {}
    for source, tracks in (("auto", auto), ("manual", subs)):
        keys = list(tracks)
        ordered = [k for k in keys if k.endswith("-orig")] + [k for lang in langs for k in keys
                                                             if k == lang or k.startswith(lang + "-")]
        for key in ordered:
            for fmt in tracks.get(key) or []:
                if fmt.get("ext") == "json3" and fmt.get("url"):
                    return source, fmt
    return None


def parse_json3(data: dict) -> list[dict]:
    """YouTube json3 captions -> [{start, end, word}] in seconds (absolute in the video)."""
    words: list[dict] = []
    for ev in data.get("events") or []:
        segs = ev.get("segs") or []
        t0 = (ev.get("tStartMs") or 0) / 1000
        dur = (ev.get("dDurationMs") or 0) / 1000
        pieces = [(t0 + (sg.get("tOffsetMs") or 0) / 1000, (sg.get("utf8") or "").strip()) for sg in segs]
        pieces = [(t, txt) for t, txt in pieces if txt and txt != "\n"]
        if not pieces:
            continue
        # Manual subtitles come as one segment per line: spread its words across the event.
        expanded: list[tuple[float, str]] = []
        for j, (t, txt) in enumerate(pieces):
            parts = txt.split()
            nxt = pieces[j + 1][0] if j + 1 < len(pieces) else t0 + dur
            step = max(0.05, (nxt - t) / max(1, len(parts)))
            expanded += [(t + k * step, w) for k, w in enumerate(parts)]
        for j, (t, w) in enumerate(expanded):
            end = expanded[j + 1][0] if j + 1 < len(expanded) else max(t + 0.3, t0 + dur)
            words.append({"start": round(t, 3), "end": round(max(end, t + 0.05), 3), "word": w})
    words.sort(key=lambda w: w["start"])
    for j in range(len(words) - 1):  # events can overlap; never let a word run past the next one
        words[j]["end"] = min(words[j]["end"], max(words[j + 1]["start"], words[j]["start"] + 0.05))
    return words


def fetch_caption_words(url: str, langs: tuple[str, ...] = ("en",)) -> dict | None:
    """Word-timed transcript from YouTube's own captions, without downloading the video."""
    with yt_dlp.YoutubeDL({**_base_opts(), "skip_download": True}) as ydl:
        info = ydl.extract_info(url, download=False)
        picked = _pick_caption_track(info, langs)
        if not picked:
            return None
        source, fmt = picked
        raw = ydl.urlopen(fmt["url"]).read().decode("utf-8")
    words = parse_json3(json.loads(raw))
    return {"source": f"youtube_{source}_captions", "words": words} if words else None
