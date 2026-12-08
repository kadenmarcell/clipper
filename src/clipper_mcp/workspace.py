"""On-disk layout for jobs.

Everything lives under CLIPPER_HOME (default: ~/Clipper) so it survives plugin updates:

    ~/Clipper/
      creators.yaml                 # allowlist (copied from the template on first run)
      jobs/<job_id>/
        info.json                   # video metadata
        signals.json                # per-second signal series
        chat.jsonl                  # chat replay (time + text only)
        moments.json                # ranked candidates
        sections.json               # downloaded windows
        sections/<id>.mp4           # downloaded window media
        sections/<id>.words.json    # word-level transcript for that window
        clips/<name>.mp4            # finished clips (+ .ass, .json sidecars)
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_DIR = PACKAGE_DIR.parent.parent


def home() -> Path:
    root = Path(os.environ.get("CLIPPER_HOME", Path.home() / "Clipper")).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    return root


def creators_file() -> Path:
    path = home() / "creators.yaml"
    if not path.exists():
        template = REPO_DIR / "config" / "creators.yaml"
        if template.exists():
            shutil.copy(template, path)
        else:
            path.write_text("creators: []\n", encoding="utf-8")
    return path


def slugify(text: str, max_len: int = 60) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-._")
    return (text or "x")[:max_len]


def job_id_for(platform: str, video_id: str) -> str:
    return slugify(f"{platform}-{video_id}")


def job_dir(job: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", job):
        raise ValueError(f"Invalid job id: {job!r}")
    path = home() / "jobs" / job
    path.mkdir(parents=True, exist_ok=True)
    return path


def existing_job_dir(job: str) -> Path:
    path = home() / "jobs" / job
    if not path.is_dir():
        raise FileNotFoundError(
            f"No job {job!r}. Run get_video_info / collect_signals on the video URL first."
        )
    return path


def save_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def list_jobs() -> list[dict]:
    jobs_root = home() / "jobs"
    out = []
    if not jobs_root.exists():
        return out
    for d in sorted(jobs_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not d.is_dir():
            continue
        info = load_json(d / "info.json", {}) or {}
        clips = sorted(p.name for p in (d / "clips").glob("*.mp4")) if (d / "clips").exists() else []
        out.append(
            {
                "job": d.name,
                "title": info.get("title"),
                "channel": info.get("channel"),
                "has_signals": (d / "signals.json").exists(),
                "has_moments": (d / "moments.json").exists(),
                "clips": clips,
            }
        )
    return out
