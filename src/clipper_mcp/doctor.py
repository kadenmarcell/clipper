"""Health check: everything the clipper needs, as the MCP server itself sees it."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .workspace import home

WIN = sys.platform.startswith("win")
MAC = sys.platform == "darwin"


def _install(win: str, mac: str, linux: str) -> str:
    return win if WIN else mac if MAC else linux


def _version_line(exe: str) -> str | None:
    path = shutil.which(exe)
    if not path:
        return None
    try:
        out = subprocess.run([path, "-version"], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, timeout=20).stdout
        return (out.splitlines() or [path])[0][:120]
    except Exception as e:  # noqa: BLE001
        return f"{path} (couldn't run: {e})"


def run(url: str | None = None) -> dict:
    checks: list[dict] = []

    def add(name: str, ok: bool | None, detail: str, fix: str = "") -> None:
        checks.append({"check": name, "status": {True: "ok", False: "PROBLEM", None: "optional"}[ok],
                       "detail": detail, **({"fix": fix} if fix and ok is False else {})})

    add("system", True, f"{platform.system()} {platform.release()}, Python {platform.python_version()}")

    for exe, pkg_win, pkg_mac in (("ffmpeg", "Gyan.FFmpeg", "ffmpeg"), ("ffprobe", "Gyan.FFmpeg", "ffmpeg")):
        line = _version_line(exe)
        add(exe, bool(line), line or "not found on PATH",
            _install(f"winget install {pkg_win}, then fully quit and reopen Claude Code",
                     f"brew install {pkg_mac}", "sudo apt install ffmpeg"))

    import yt_dlp

    add("yt-dlp", True, f"version {yt_dlp.version.__version__} (bundled with the plugin)")
    try:
        import yt_dlp_ejs  # noqa: F401

        add("youtube solver scripts", True, "yt-dlp-ejs installed")
    except ImportError:
        add("youtube solver scripts", False, "yt-dlp-ejs missing",
            "Update the plugin: /plugin marketplace update clipper, then /plugin update clipper@clipper")

    from .sources.ytdlp import js_runtimes

    rts = js_runtimes()
    add("javascript runtime (YouTube downloads)", bool(rts),
        ", ".join(f"{k}: {v.get('path', 'on PATH')}" for k, v in rts.items()) or "none found",
        _install("winget install DenoLand.Deno, then restart Claude Code", "brew install deno",
                 "curl -fsSL https://deno.land/install.sh | sh"))

    from .transcribe import run_worker

    try:
        proc = run_worker(["check"], timeout=180)
        info = json.loads((proc.stdout or "{}").strip().splitlines()[-1]) if proc.returncode == 0 else {}
        if info.get("ok"):
            cached = info.get("model_cached")
            add("transcription (faster-whisper)", True,
                f"faster-whisper {info.get('faster_whisper')}, ctranslate2 {info.get('ctranslate2')}, "
                f"GPU devices: {info.get('cuda_devices')}, model '{info.get('model')}' "
                f"{'downloaded' if cached else 'not downloaded yet (ask Claude to prepare the transcriber)'}")
        else:
            add("transcription (faster-whisper)", False,
                info.get("error") or (proc.stderr or "").strip()[-600:] or f"worker exit code {proc.returncode}",
                "Update the plugin; YouTube videos can still use YouTube's captions meanwhile.")
    except Exception as e:  # noqa: BLE001
        add("transcription (faster-whisper)", False, str(e)[-600:], "Update the plugin and restart Claude Code.")

    try:
        probe = home() / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        free_gb = shutil.disk_usage(home()).free / 1e9
        add("workspace", free_gb > 2, f"{home()} (free space {free_gb:.0f} GB)",
            "Free up disk space, or set CLIPPER_HOME to a drive with room.")
    except Exception as e:  # noqa: BLE001
        add("workspace", False, f"{home()}: {e}", "Set CLIPPER_HOME to a folder you can write to.")

    cookies = os.environ.get("CLIPPER_COOKIES_FROM_BROWSER") or os.environ.get("CLIPPER_COOKIES_FILE")
    add("youtube login cookies", None, cookies or "not set (only needed if YouTube asks to confirm you're not a bot)")
    twitch = bool(os.environ.get("TWITCH_CLIENT_ID") and os.environ.get("TWITCH_CLIENT_SECRET"))
    add("twitch clip view counts", None, "keys set" if twitch else "not set (optional, improves Twitch ranking)")

    if url:
        _check_url(url, add)

    problems = [c for c in checks if c["status"] == "PROBLEM"]
    return {
        "summary": "All good." if not problems else f"{len(problems)} problem(s) found: "
        + "; ".join(c["check"] for c in problems),
        "checks": checks,
    }


def _check_url(url: str, add) -> None:
    from .sources import ytdlp

    try:
        info = ytdlp.fetch_info(url)
        add("video info", True, f"{info.get('title')!r}, {int(info.get('duration') or 0)} s, "
            f"Most Replayed: {'yes' if info.get('heatmap') else 'no'}")
    except Exception as e:  # noqa: BLE001
        from .errors import download_hint

        add("video info", False, str(e)[-500:], download_hint(str(e)))
        return
    if "youtube" in url or "youtu.be" in url:
        try:
            cap = ytdlp.fetch_caption_words(url)
            add("youtube captions", None,
                f"{len(cap['words'])} words ({cap['source']})" if cap else "none (local transcription will be used)")
        except Exception as e:  # noqa: BLE001
            add("youtube captions", None, f"couldn't read: {str(e)[-200:]}")
    start = min(60.0, max(0.0, (info.get("duration") or 20) / 2))
    with tempfile.TemporaryDirectory() as tmp:
        try:
            path = ytdlp.download_section(url, start, start + 6, Path(tmp) / "test.mp4", max_height=360)
            add("test download (6 s)", True, f"ok, {path.stat().st_size // 1024} KB")
        except Exception as e:  # noqa: BLE001
            from .errors import download_hint

            add("test download (6 s)", False, str(e)[-500:], download_hint(str(e)))
