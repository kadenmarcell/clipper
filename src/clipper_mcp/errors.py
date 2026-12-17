"""Errors that tell the user what failed and what to do about it."""
from __future__ import annotations

import logging
import traceback

from .workspace import home

DOCTOR = "Ask Claude to 'run the clipper doctor' for a full check."


class ClipperError(RuntimeError):
    def __init__(self, stage: str, message: str, hint: str = ""):
        self.stage, self.message, self.hint = stage, message, hint or DOCTOR
        super().__init__(self.render())

    def render(self) -> str:
        return f"[{self.stage} failed] {self.message}\nFix: {self.hint}\nLog: {log_path()}"


def log_path():
    return home() / "clipper.log"


def get_logger() -> logging.Logger:
    log = logging.getLogger("clipper")
    if not log.handlers:
        handler = logging.FileHandler(log_path(), encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False  # file only; keep the server's stderr quiet
    return log


def download_hint(msg: str) -> str:
    m = msg.lower()
    if "confirm you" in m and "bot" in m or "sign in" in m:
        return ("YouTube wants a logged-in browser. Set CLIPPER_COOKIES_FROM_BROWSER=chrome (or edge/firefox) "
                "in the env block of ~/.claude/settings.json, then restart Claude Code.")
    if "ffmpeg" in m and ("not found" in m or "not installed" in m):
        return "ffmpeg isn't visible to the plugin. Install it (winget install Gyan.FFmpeg) and restart Claude Code."
    if ("format is not available" in m or "javascript" in m or "challenge" in m
            or "only images are available" in m or "n function" in m):
        return ("yt-dlp couldn't unlock YouTube's video formats (needs a JavaScript runtime). Update the plugin; "
                "if it persists, install Deno (winget install DenoLand.Deno) and restart Claude Code.")
    if "http error 403" in m:
        return "The site refused the download (403). Update the plugin (yt-dlp fixes these often) and try again."
    if "private" in m or "unavailable" in m or "members-only" in m:
        return "The video is private, removed, region-locked or members-only."
    return DOCTOR


def describe(exc: BaseException, stage: str = "tool") -> str:
    """Turn any exception into a readable error, logging the traceback."""
    get_logger().error("%s: %s\n%s", stage, exc, "".join(traceback.format_exception(exc)))
    if isinstance(exc, ClipperError):
        return exc.render()
    msg = str(exc).strip() or repr(exc)
    return ClipperError(stage, f"{type(exc).__name__}: {msg[-800:]}").render()
