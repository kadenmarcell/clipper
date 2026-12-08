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
