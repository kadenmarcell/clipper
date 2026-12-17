"""Runs faster-whisper in its own process so a native crash can't take down the MCP server.

    python -m clipper_mcp.transcribe_worker transcribe <media> <out.json> [language]
    python -m clipper_mcp.transcribe_worker prepare      # download the model
    python -m clipper_mcp.transcribe_worker check        # print environment info as JSON
"""
from __future__ import annotations

import json
import os
import sys


def _model_name() -> str:
    return os.environ.get("CLIPPER_WHISPER_MODEL", "small")


def _self_test(model_cached: bool) -> None:
    """Decode a generated 1 s tone, and run it through Whisper if the model is already downloaded.

    Importing faster-whisper isn't enough: an incompatible PyAV only fails once audio is decoded.
    """
    import math
    import struct
    import tempfile
    import wave
    from pathlib import Path

    from faster_whisper import decode_audio

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "tone.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i * 0.17))) for i in range(16000)))
        if len(decode_audio(str(path))) == 0:
            raise RuntimeError("decoding a test tone returned no audio")
        if model_cached:
            from .transcribe import transcribe_words

            transcribe_words(path, "en")


def check() -> dict:
    out: dict = {"model": _model_name()}
    try:
        import ctranslate2
        import faster_whisper

        out["faster_whisper"] = getattr(faster_whisper, "__version__", "?")
        out["ctranslate2"] = ctranslate2.__version__
        try:
            out["cuda_devices"] = ctranslate2.get_cuda_device_count()
        except Exception:  # noqa: BLE001
            out["cuda_devices"] = 0
        try:
            from faster_whisper.utils import _MODELS
            from huggingface_hub import try_to_load_from_cache

            repo = _MODELS.get(out["model"], out["model"])
            cached = try_to_load_from_cache(repo, "model.bin")
            out["model_cached"] = isinstance(cached, str)
        except Exception:  # noqa: BLE001
            out["model_cached"] = None
        _self_test(bool(out["model_cached"]))
        out["ok"] = True
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def main(argv: list[str]) -> int:
    if os.environ.get("CLIPPER_WORKER_TEST_CRASH"):
        print("simulated native crash", file=sys.stderr)
        return 3
    cmd = argv[0] if argv else ""
    if cmd == "check":
        print(json.dumps(check()))
        return 0
    from .transcribe import _model, transcribe_words

    if cmd == "prepare":
        _model(_model_name())
        print(json.dumps({"ok": True, "model": _model_name()}))
        return 0
    if cmd == "transcribe" and len(argv) >= 3:
        data = transcribe_words(__import__("pathlib").Path(argv[1]), argv[3] if len(argv) > 3 else None)
        with open(argv[2], "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
