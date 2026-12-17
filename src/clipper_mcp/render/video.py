"""ffmpeg rendering: cut a window, reframe to 9:16, burn captions, normalize loudness."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

W, H = 1080, 1920
LAYOUTS = ("blur-pad", "center-crop", "stack")


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    return {
        "width": v.get("width"),
        "height": v.get("height"),
        "duration": float(data["format"].get("duration", 0)),
        "has_audio": any(s["codec_type"] == "audio" for s in data["streams"]),
    }


def _box(box: list[float] | None, default: list[float]) -> str:
    x, y, w, h = box or default
    return f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}"


def video_filter(layout: str, ass_name: str | None, *, crop_x: float = 0.5,
                 facecam_box: list[float] | None = None, gameplay_box: list[float] | None = None,
                 top_ratio: float = 0.4) -> str:
    if layout == "center-crop":
        chain = (f"[0:v]scale=-2:{H},crop={W}:{H}:(iw-{W})*{crop_x}:0,setsar=1[v0]")
    elif layout == "stack":
        top_h = int(H * top_ratio) // 2 * 2
        bot_h = H - top_h
        chain = (
            f"[0:v]split[a][b];"
            f"[a]{_box(facecam_box, [0.75, 0.0, 0.25, 0.28])},scale={W}:{top_h}:force_original_aspect_ratio=increase,crop={W}:{top_h}[top];"
            f"[b]{_box(gameplay_box, [0.0, 0.0, 1.0, 1.0])},scale={W}:{bot_h}:force_original_aspect_ratio=increase,crop={W}:{bot_h}[bot];"
            f"[top][bot]vstack,setsar=1[v0]"
        )
    else:  # blur-pad
        chain = (
            f"[0:v]split[a][b];"
            f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:2,eq=brightness=-0.10[bg];"
            f"[b]scale={W}:-2[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2-120,setsar=1[v0]"
        )
    if ass_name:
        chain += f";[v0]subtitles={ass_name}[v]"
    else:
        chain += ";[v0]null[v]"
    return chain


def render(source: Path, out: Path, start: float, duration: float, layout: str = "blur-pad",
           ass_path: Path | None = None, fps: int = 30, **layout_opts) -> Path:
    if layout not in LAYOUTS:
        raise ValueError(f"layout must be one of {LAYOUTS}")
    out.parent.mkdir(parents=True, exist_ok=True)
    info = probe(source)
    # Run inside the clip folder and reference the .ass by bare name: avoids ffmpeg filter
    # path-escaping problems (Windows drive letters, spaces, colons).
    workdir = (ass_path.parent if ass_path else out.parent).resolve()
    vf = video_filter(layout, ass_path.name if ass_path else None, **layout_opts)
    cmd = [
        "ffmpeg", "-nostdin", "-y", "-v", "error",
        "-ss", f"{max(0.0, start):.3f}", "-t", f"{duration:.3f}", "-i", str(source.resolve()),
        "-filter_complex", vf, "-map", "[v]",
    ]
    if info["has_audio"]:
        cmd += ["-map", "0:a:0", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "48000"]
    cmd += [
        "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out.resolve()),
    ]
    proc = subprocess.run(cmd, cwd=workdir, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip()[-1500:]}")
    return out
