"""MCP server exposing the clipping pipeline to Claude."""
from __future__ import annotations

import functools
import os
import sys
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import creators, doctor as doctor_mod, pipeline
from .errors import describe, get_logger
from .sources import ytdlp
from .workspace import home, list_jobs

Transcriber = Literal["auto", "captions", "whisper"]

mcp = MCPServer(
    "clipper",
    instructions=(
        "Tools for finding the most-watched / most-hyped moments of YouTube, Twitch and Kick "
        "videos and rendering 9:16 captioned clips for TikTok and YouTube Shorts. Typical flow: "
        "get_video_info -> collect_signals -> rank_moments -> get_transcript (+ get_chat_excerpt) "
        "for each candidate -> choose exact start/end on sentence boundaries -> render_clip. "
        "Always check creator_permission and tell the user when it is 'unknown' or 'denied'. "
        "If any tool fails, call doctor (with the video URL) and relay its fixes to the user."
    ),
)


def safe(fn):
    """Turn every failure into a readable error (stage, cause, fix) and log the traceback.

    It must be a ToolError: the MCP server hides the text of any other exception from Claude, which is
    why failures used to show up as a bare "Error executing tool ..." with no reason.
    """

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        get_logger().info("call %s %s", fn.__name__, {k: v for k, v in kwargs.items() if k != "caption_style"})
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            raise ToolError(describe(exc, fn.__name__)) from exc

    return wrapper


@mcp.tool()
@safe
def get_video_info(url: str) -> dict:
    """Fetch metadata for a YouTube / Twitch VOD / Kick VOD URL (or a local video file path).
    Returns the job id used by every other tool, duration, views, whether YouTube's
    'Most Replayed' heatmap exists, chapters, and the creator's permission status from
    creators.yaml."""
    return pipeline.info_summary(pipeline.video_info(url))


@mcp.tool()
@safe
def collect_signals(url_or_job: str, include_chat: bool = True,
                    include_audio: Literal["auto", "yes", "no"] = "auto",
                    include_clips: bool = True) -> dict:
    """Collect 'interest' signals for a video: YouTube Most Replayed heatmap, chat replay
    rate + hype (Twitch, YouTube stream replays, Kick best effort), existing community clips
    with view counts (Twitch needs TWITCH_CLIENT_ID/SECRET), and audio loudness.
    Can take a few minutes on long VODs (chat download). Reports which signals succeeded."""
    return pipeline.collect_signals(url_or_job, include_chat, include_audio, include_clips)


@mcp.tool()
@safe
def rank_moments(job: str, top_n: int = 8, clip_seconds: int = 45, min_gap_seconds: int = 90,
                 skip_intro_seconds: int = 0, weights: dict[str, float] | None = None) -> dict:
    """Fuse the collected signals and return the top candidate moments, each with a suggested
    [start, end] window, the peak second, a score breakdown per signal, and a preview link.
    weights can override defaults: heatmap 3.0, clips 2.5, chat_hype 1.6, chat_rate 1.2, audio 0.8.
    Use skip_intro_seconds to ignore 'starting soon' screens on streams."""
    return pipeline.rank(job, top_n, clip_seconds, min_gap_seconds, weights, skip_intro_seconds)


@mcp.tool()
@safe
def get_transcript(job: str, start: float, end: float, transcriber: Transcriber = "auto") -> dict:
    """Timestamped transcript (absolute seconds in the source) for [start, end]. Use it to see what is
    said around a candidate and pick sentence-aligned boundaries. transcriber: auto (YouTube's own
    captions when available - fast, no download - else local Whisper on just that window), captions,
    or whisper (more accurate punctuation; downloads the window and transcribes it locally)."""
    return pipeline.transcript(job, start, end, transcriber)


@mcp.tool()
@safe
def get_chat_excerpt(job: str, start: float, end: float, limit: int = 80) -> dict:
    """Sample of chat messages in [start, end] (if chat replay was collected) — shows how
    viewers reacted, which helps judge whether a moment is funny / shocking / clip-worthy."""
    return pipeline.chat_excerpt(job, start, end, limit)


@mcp.tool()
@safe
def render_clip(job: str, start: float, end: float, hook: str = "",
                layout: Literal["blur-pad", "center-crop", "stack"] | None = None,
                credit: str | None = None, name: str | None = None, captions: bool = True,
                caption_style: dict | None = None, crop_x: float = 0.5,
                facecam_box: list[float] | None = None, gameplay_box: list[float] | None = None,
                transcriber: Transcriber = "auto") -> dict:
    """Render a 1080x1920 MP4: cut [start, end] (absolute seconds), reframe to 9:16, burn
    word-timed captions (active word highlighted), show `hook` as a title for the first 3 s,
    and a creator credit. layout: blur-pad (any video), center-crop (crop_x 0..1 picks the
    horizontal position), stack (facecam over gameplay; boxes are [x,y,w,h] fractions, default
    from creators.yaml). caption_style keys: font, size, primary, highlight (RRGGBB), uppercase,
    max_words, margin_v. Refuses creators marked 'denied'."""
    return pipeline.render_clip(job, start, end, hook=hook, layout=layout, credit=credit, name=name,
                                captions=captions, caption_style=caption_style, crop_x=crop_x,
                                facecam_box=facecam_box, gameplay_box=gameplay_box, transcriber=transcriber)


@mcp.tool()
@safe
def recent_videos(channel_url: str, limit: int = 10) -> dict:
    """List a channel's latest uploads or VODs (e.g. https://www.youtube.com/@name/videos,
    https://www.youtube.com/@name/streams, https://www.twitch.tv/name/videos?filter=archives)."""
    return {"videos": ytdlp.recent_videos(channel_url, limit)}


@mcp.tool()
@safe
def creators_list() -> dict:
    """List creators in the allowlist (creators.yaml) with permission status, credit line and layout."""
    return {"file": str(home() / "creators.yaml"), "permission_levels": creators.PERMISSION_LEVELS,
            "creators": creators.list_creators()}


@mcp.tool()
@safe
def creators_upsert(handle: str, permission_status: str | None = None,
                    permission_source: str | None = None, platforms: dict[str, str] | None = None,
                    aliases: list[str] | None = None, credit: str | None = None,
                    layout: str | None = None, facecam_box: list[float] | None = None,
                    gameplay_box: list[float] | None = None, notes: str | None = None) -> dict:
    """Add or update a creator. permission_status: clipping_program | permission | public_ok |
    unknown | denied. Record where permission came from in permission_source (link / date)."""
    return creators.upsert_creator(handle, permission_status=permission_status,
                                   permission_source=permission_source, platforms=platforms,
                                   aliases=aliases, credit=credit, layout=layout,
                                   facecam_box=facecam_box, gameplay_box=gameplay_box, notes=notes)


@mcp.tool()
@safe
def list_jobs_and_clips() -> dict:
    """Show previous jobs and the clips rendered for each, plus the workspace folder."""
    return {"workspace": str(home()), "jobs": list_jobs()}


@mcp.tool()
@safe
def doctor(url: str | None = None) -> dict:
    """Health check of everything the clipper needs on this computer: ffmpeg, the YouTube JavaScript
    runtime, transcription, disk space, optional keys. Give a video URL to also test reading its info,
    its captions and a 6-second download. Each problem comes with the exact fix to tell the user."""
    return doctor_mod.run(url)


@mcp.tool()
@safe
def prepare_transcriber(model: str | None = None) -> dict:
    """Download the local Whisper transcription model ahead of time (one-time, ~500 MB for 'small'),
    so the first clip doesn't time out. model: tiny | base | small (default) | medium | large-v3."""
    from .transcribe import run_worker

    if model:
        os.environ["CLIPPER_WHISPER_MODEL"] = model
    proc = run_worker(["prepare"], timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "").strip()[-1000:] or f"exit code {proc.returncode}")
    return {"ok": True, "model": os.environ.get("CLIPPER_WHISPER_MODEL", "small")}


def main() -> None:
    if os.environ.get("CLIPPER_DEBUG"):
        print(f"clipper-mcp starting, workspace={home()}", file=sys.stderr)
    mcp.run()


if __name__ == "__main__":
    main()
