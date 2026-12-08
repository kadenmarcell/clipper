"""Orchestration used by the MCP tools. Kept free of MCP code so it is easy to test."""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
from pathlib import Path

import numpy as np

from . import creators, scoring
from .render import captions as cap
from .render import video as vid
from .signals import audio as audio_sig
from .signals import chat as chat_sig
from .signals import clips as clips_sig
from .signals import heatmap as heat_sig
from .sources import kick, twitch, ytdlp
from .sources.platform import (detect_platform, fmt_ts, kick_vod_id, timestamp_url,
                               twitch_vod_id)
from .workspace import (existing_job_dir, job_dir, job_id_for, load_json, save_json,
                        slugify)

MAX_AUDIO_HOURS = float(os.environ.get("CLIPPER_MAX_AUDIO_HOURS", "4"))


# ---------------------------------------------------------------- info
def _is_local(src: str) -> bool:
    return not src.startswith(("http://", "https://")) and Path(src).expanduser().exists()


def _resolve_job(url_or_job: str) -> tuple[str, dict]:
    """Accept a URL, a local file path or an existing job id."""
    if url_or_job.startswith(("http://", "https://")) or _is_local(url_or_job):
        info = video_info(url_or_job)
        return info["job"], info
    d = existing_job_dir(url_or_job)
    return url_or_job, load_json(d / "info.json")


def video_info(src: str) -> dict:
    if _is_local(src):
        path = Path(src).expanduser().resolve()
        p = vid.probe(path)
        vid_id = path.stem + "-" + hashlib.sha1(str(path).encode()).hexdigest()[:6]
        info = {
            "id": vid_id, "title": path.stem, "channel": None, "duration": p["duration"],
            "view_count": None, "heatmap": [], "chapters": [], "webpage_url": str(path),
            "was_live": False, "local_path": str(path),
        }
        platform = "local"
    else:
        platform = detect_platform(src)
        info = ytdlp.fetch_info(src)
    job = job_id_for(platform, info["id"] or slugify(src))
    info.update({"job": job, "platform": platform, "source": src})
    save_json(job_dir(job) / "info.json", info)
    return info


def info_summary(info: dict) -> dict:
    perm = creators.permission_report(info.get("channel"), info.get("platform"))
    return {
        "job": info["job"],
        "platform": info["platform"],
        "title": info.get("title"),
        "channel": info.get("channel"),
        "duration": fmt_ts(info.get("duration") or 0),
        "duration_seconds": info.get("duration"),
        "views": info.get("view_count"),
        "has_most_replayed_heatmap": bool(info.get("heatmap")),
        "was_live_stream": info.get("was_live"),
        "chapters": info.get("chapters")[:30] if info.get("chapters") else [],
        "creator_permission": perm,
    }


# ---------------------------------------------------------------- signals
def collect_signals(url_or_job: str, include_chat: bool = True, include_audio: str = "auto",
                    include_clips: bool = True) -> dict:
    job, info = _resolve_job(url_or_job)
    d = job_dir(job)
    platform = info["platform"]
    url = info["source"]
    duration = float(info.get("duration") or 0)
    n = int(math.ceil(duration)) or 1
    signals: dict[str, list[float]] = {}
    report: dict[str, str] = {}

    # 1. YouTube Most Replayed
    if info.get("heatmap"):
        signals["heatmap"] = heat_sig.heatmap_series(info["heatmap"], n).tolist()
        report["heatmap"] = f"ok ({len(info['heatmap'])} segments)"
    elif platform == "youtube":
        report["heatmap"] = "not available (video too new / too few views)"

    # 2. Chat replay
    if include_chat and platform in ("youtube", "twitch", "kick"):
        try:
            if platform == "kick":
                meta = kick.vod_meta(kick_vod_id(url) or "") if kick_vod_id(url) else None
                msgs = kick.chat_replay(meta, duration) if meta else []
            elif platform == "youtube" and not info.get("was_live"):
                msgs = []
                report["chat"] = "skipped (not a stream replay — no chat)"
            else:
                msgs = chat_sig.fetch_chat_replay(url)
            if msgs:
                with open(d / "chat.jsonl", "w", encoding="utf-8") as f:
                    for m in msgs:
                        f.write(json.dumps(m, ensure_ascii=False) + "\n")
                rate, hype = chat_sig.chat_series(msgs, n)
                signals["chat_rate"], signals["chat_hype"] = rate.tolist(), hype.tolist()
                report["chat"] = f"ok ({len(msgs)} messages)"
            else:
                report.setdefault("chat", "no chat replay found")
        except Exception as e:  # noqa: BLE001
            report["chat"] = f"failed: {type(e).__name__}: {str(e)[:200]}"

    # 3. Community clips
    if include_clips and platform in ("twitch", "kick"):
        try:
            if platform == "twitch":
                if not twitch.have_credentials():
                    report["clips"] = "skipped (set TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET to use clip view counts)"
                    clips = None
                else:
                    clips = twitch.vod_clips(twitch_vod_id(url) or "")
            else:
                meta = kick.vod_meta(kick_vod_id(url) or "") if kick_vod_id(url) else None
                clips = kick.vod_clips(meta) if meta else []
            if clips:
                signals["clips"] = clips_sig.clips_series(clips, n).tolist()
                save_json(d / "clips.json", clips)
                report["clips"] = f"ok ({len(clips)} clips, top views {max(c['views'] for c in clips)})"
            elif clips is not None:
                report["clips"] = "no clips found for this VOD"
        except Exception as e:  # noqa: BLE001
            report["clips"] = f"failed: {type(e).__name__}: {str(e)[:200]}"

    # 4. Audio loudness
    want_audio = include_audio == "yes" or (include_audio == "auto" and (
        platform == "local" or duration <= MAX_AUDIO_HOURS * 3600))
    if want_audio:
        try:
            media = Path(info["local_path"]) if platform == "local" else ytdlp.download_audio(url, d / "audio")
            signals["audio"] = audio_sig.loudness_series(media, n).tolist()
            report["audio"] = "ok"
            if platform != "local":
                media.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001
            report["audio"] = f"failed: {type(e).__name__}: {str(e)[:200]}"
    elif include_audio != "no":
        report["audio"] = f"skipped (longer than {MAX_AUDIO_HOURS}h; pass include_audio='yes' to force)"

    save_json(d / "signals.json", {"duration": duration, "signals": signals, "collected_at": time.time()})
    return {"job": job, "signals_collected": sorted(signals), "report": report,
            "next": "Call rank_moments with this job id."}


# ---------------------------------------------------------------- ranking
def rank(job: str, top_n: int = 8, clip_seconds: int = 45, min_gap_seconds: int = 90,
         weights: dict | None = None, skip_intro_seconds: int = 0) -> dict:
    d = existing_job_dir(job)
    data = load_json(d / "signals.json")
    if not data:
        raise FileNotFoundError("No signals yet — run collect_signals first.")
    info = load_json(d / "info.json")
    sig = {k: np.asarray(v, dtype=float) for k, v in data["signals"].items()}
    moments = scoring.rank_moments(sig, data["duration"], top_n=top_n, clip_seconds=clip_seconds,
                                   min_gap=min_gap_seconds, weights=weights,
                                   skip_intro=skip_intro_seconds)
    chapters = info.get("chapters") or []
    for m in moments:
        m["start_ts"], m["end_ts"], m["peak_ts"] = fmt_ts(m["start"]), fmt_ts(m["end"]), fmt_ts(m["peak"])
        m["preview_url"] = timestamp_url(info["source"], info["platform"], max(0, m["peak"] - 15))
        ch = next((c for c in chapters if (c["start"] or 0) <= m["peak"] < (c["end"] or 1e12)), None)
        if ch:
            m["chapter"] = ch["title"]
    save_json(d / "moments.json", moments)
    return {"job": job, "signals_used": sorted(sig), "moments": moments}


def chat_excerpt(job: str, start: float, end: float, limit: int = 80) -> dict:
    d = existing_job_dir(job)
    path = d / "chat.jsonl"
    if not path.exists():
        return {"messages": [], "note": "no chat saved for this job"}
    msgs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = json.loads(line)
            if start <= m["time"] <= end:
                msgs.append(m)
    step = max(1, len(msgs) // limit) if limit else 1
    sample = msgs[::step][:limit]
    return {
        "total_in_window": len(msgs),
        "messages_per_second": round(len(msgs) / max(1, end - start), 2),
        "sample": [f"[{fmt_ts(m['time'])}] {m['text'][:120]}" for m in sample],
    }


# ---------------------------------------------------------------- sections + transcripts
def ensure_section(job: str, start: float, end: float, pad: float = 20) -> dict:
    d = existing_job_dir(job)
    info = load_json(d / "info.json")
    sections = load_json(d / "sections.json", [])
    for s in sections:
        if s["start"] <= start and s["end"] >= end and Path(s["file"]).exists():
            return s
    if info["platform"] == "local":
        s = {"id": "full", "start": 0.0, "end": float(info["duration"]), "file": info["local_path"]}
    else:
        a = max(0.0, start - pad)
        b = min(float(info.get("duration") or end + pad), end + pad)
        sid = f"s{int(a)}-{int(b)}"
        path = ytdlp.download_section(info["source"], a, b, d / "sections" / f"{sid}.mp4")
        actual = vid.probe(path)["duration"]
        s = {"id": sid, "start": a, "end": a + actual, "file": str(path)}
    sections = [x for x in sections if x["id"] != s["id"]] + [s]
    save_json(d / "sections.json", sections)
    return s


def _section_words(job: str, section: dict) -> dict:
    d = existing_job_dir(job)
    cache = d / "sections" / f"{section['id']}.words.json"
    data = load_json(cache)
    if data is None:
        from .transcribe import transcribe_words  # heavy import, only when needed

        data = transcribe_words(Path(section["file"]))
        save_json(cache, data)
    return data


def transcript(job: str, start: float, end: float) -> dict:
    sec = ensure_section(job, start, end)
    data = _section_words(job, sec)
    off = sec["start"]
    lines = []
    for s in data["segments"]:
        a, b = s["start"] + off, s["end"] + off
        if b >= start and a <= end:
            lines.append(f"[{fmt_ts(a)} | {a:.1f}s] {s['text']}")
    return {"job": job, "window": [start, end], "language": data.get("language"),
            "lines": lines, "word_count": sum(1 for w in data["words"] if start <= w["start"] + off <= end)}


# ---------------------------------------------------------------- render
def render_clip(job: str, start: float, end: float, hook: str = "", layout: str | None = None,
                credit: str | None = None, name: str | None = None, captions: bool = True,
                caption_style: dict | None = None, crop_x: float = 0.5,
                facecam_box: list[float] | None = None, gameplay_box: list[float] | None = None,
                override_permission: bool = False) -> dict:
    if end <= start:
        raise ValueError("end must be after start")
    d = existing_job_dir(job)
    info = load_json(d / "info.json")
    c = creators.find_creator(info.get("channel"), info.get("platform"))
    status = (c or {}).get("permission_status", "unknown")
    if status == "denied" and not override_permission:
        raise PermissionError(f"{c['handle']} is marked 'denied' in creators.yaml — not rendering.")
    layout = layout or (c or {}).get("layout") or "blur-pad"
    facecam_box = facecam_box or (c or {}).get("facecam_box")
    gameplay_box = gameplay_box or (c or {}).get("gameplay_box")
    if credit is None:
        credit = (c or {}).get("credit") or (f"via {info['channel']}" if info.get("channel") else "")

    sec = ensure_section(job, start, end)
    duration = end - start
    words = []
    if captions:
        data = _section_words(job, sec)
        rel = start - sec["start"]
        words = [{"start": w["start"] - rel, "end": w["end"] - rel, "word": w["word"]}
                 for w in data["words"] if w["end"] - rel > 0 and w["start"] - rel < duration]
    style = cap.CaptionStyle(**(caption_style or {}))
    name = slugify(name or f"{job}-{int(start)}-{int(end)}")
    clips_dir = d / "clips"
    clips_dir.mkdir(exist_ok=True)
    ass = clips_dir / f"{name}.ass"
    ass.write_text(cap.build_ass(words, duration, hook=hook, credit=credit, style=style), encoding="utf-8")
    out = clips_dir / f"{name}.mp4"
    vid.render(Path(sec["file"]), out, start - sec["start"], duration, layout=layout, ass_path=ass,
               crop_x=crop_x, facecam_box=facecam_box, gameplay_box=gameplay_box)
    p = vid.probe(out)
    meta = {
        "file": str(out), "job": job, "source": info.get("source"), "title": info.get("title"),
        "channel": info.get("channel"), "start": start, "end": end, "start_ts": fmt_ts(start),
        "hook": hook, "credit": credit, "layout": layout, "permission_status": status,
        "width": p["width"], "height": p["height"], "duration": round(p["duration"], 2),
        "size_mb": round(out.stat().st_size / 1e6, 1),
        "transcript": " ".join(w["word"] for w in words),
    }
    save_json(clips_dir / f"{name}.json", meta)
    if status == "unknown":
        meta["warning"] = ("Creator permission unknown — clips may get claimed. "
                           "Check if they run a clipping program, then record it with creators_upsert.")
    return meta
