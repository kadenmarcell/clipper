"""Local, free transcription with word timestamps (faster-whisper).

CLIPPER_WHISPER_MODEL: tiny | base | small (default) | medium | large-v3 | distil-large-v3
The model downloads once on first use (small ≈ 500 MB).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=2)
def _model(name: str):
    from faster_whisper import WhisperModel

    device = os.environ.get("CLIPPER_WHISPER_DEVICE", "auto")
    compute = os.environ.get("CLIPPER_WHISPER_COMPUTE", "int8" if device in ("auto", "cpu") else "float16")
    return WhisperModel(name, device=device, compute_type=compute)


def transcribe_words(media: Path, language: str | None = None) -> dict:
    model = _model(os.environ.get("CLIPPER_WHISPER_MODEL", "small"))
    segments, info = model.transcribe(
        str(media),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400},
        condition_on_previous_text=False,
    )
    words, segs = [], []
    for seg in segments:
        segs.append({"start": round(seg.start, 2), "end": round(seg.end, 2), "text": seg.text.strip()})
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append({"start": round(w.start, 3), "end": round(w.end, 3), "word": text})
    return {"language": info.language, "segments": segs, "words": words}


# ---------------------------------------------------------------- process isolation
def _worker_env() -> dict:
    import os as _os

    env = dict(_os.environ)
    # Windows: torch/numpy/ctranslate2 can each ship an OpenMP runtime; loading two aborts the process.
    env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def run_worker(args: list[str], timeout: float) -> "subprocess.CompletedProcess[str]":
    import subprocess
    import sys

    from .errors import ClipperError

    try:
        return subprocess.run(
            [sys.executable, "-m", "clipper_mcp.transcribe_worker", *args],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=_worker_env(),
        )
    except subprocess.TimeoutExpired:
        raise ClipperError(
            "transcribe", f"Transcription took longer than {int(timeout)} s and was stopped.",
            "The first run downloads the Whisper model (~500 MB): ask Claude to 'prepare the transcriber' "
            "first, or set CLIPPER_WHISPER_MODEL=base for faster transcription.",
        ) from None


def transcribe_isolated(media: Path, out_json: Path, language: str | None = None) -> dict:
    import json
    import os as _os

    from .errors import ClipperError

    timeout = float(_os.environ.get("CLIPPER_TRANSCRIBE_TIMEOUT", "900"))
    args = ["transcribe", str(media), str(out_json)] + ([language] if language else [])
    proc = run_worker(args, timeout)
    if proc.returncode != 0 or not out_json.exists():
        tail = (proc.stderr or "").strip()[-1200:] or f"exit code {proc.returncode}, no output"
        raise ClipperError(
            "transcribe", f"The transcription process failed: {tail}",
            "Ask Claude to 'run the clipper doctor'. For YouTube videos, transcripts can also come from "
            "YouTube's own captions (transcriber='captions').",
        )
    return json.loads(out_json.read_text(encoding="utf-8"))
