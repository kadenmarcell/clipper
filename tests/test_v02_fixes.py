"""Tests for the 0.2.0 reliability fixes."""
import subprocess

import pytest

from clipper_mcp import doctor, errors, pipeline, server, transcribe
from clipper_mcp.render import video as vid
from clipper_mcp.signals import audio
from clipper_mcp.sources import ytdlp
from clipper_mcp.workspace import job_dir, save_json

JSON3 = {
    "events": [
        {"tStartMs": 0, "dDurationMs": 5000},  # window event, no segs
        {"tStartMs": 1000, "dDurationMs": 2000,
         "segs": [{"utf8": "bro"}, {"utf8": " there", "tOffsetMs": 400}, {"utf8": " is", "tOffsetMs": 800}]},
        {"tStartMs": 2900, "dDurationMs": 100, "segs": [{"utf8": "\n"}]},
        {"tStartMs": 3000, "dDurationMs": 1500, "segs": [{"utf8": "no way he did it"}]},  # manual-style line
    ]
}


def test_parse_json3_word_timing():
    words = ytdlp.parse_json3(JSON3)
    assert [w["word"] for w in words] == ["bro", "there", "is", "no", "way", "he", "did", "it"]
    assert words[0]["start"] == 1.0 and words[1]["start"] == pytest.approx(1.4)
    assert words[2]["end"] <= words[3]["start"]          # no overlap into the next word
    assert words[3]["start"] == 3.0 and words[-1]["start"] < 4.5
    assert all(w["end"] > w["start"] for w in words)


def test_pick_caption_track_prefers_original_auto_json3():
    info = {"automatic_captions": {"de": [{"ext": "json3", "url": "u-de"}],
                                   "en-orig": [{"ext": "vtt", "url": "v"}, {"ext": "json3", "url": "u-orig"}]},
            "subtitles": {"en": [{"ext": "json3", "url": "u-manual"}]}}
    assert ytdlp._pick_caption_track(info, ("en",)) == ("auto", {"ext": "json3", "url": "u-orig"})
    assert ytdlp._pick_caption_track({"subtitles": {"en-US": [{"ext": "json3", "url": "m"}]}}, ("en",))[0] == "manual"
    assert ytdlp._pick_caption_track({}, ("en",)) is None


def test_js_runtime_bundled():
    rts = ytdlp.js_runtimes()
    assert "deno" in rts and rts["deno"].get("path")
    assert ytdlp._base_opts()["js_runtimes"] == rts


def test_ffmpeg_never_reads_stdin(sample_video, tmp_path, monkeypatch):
    calls = []
    real = subprocess.run

    def spy(cmd, *a, **kw):
        calls.append((cmd, kw))
        return real(cmd, *a, **kw)

    monkeypatch.setattr(subprocess, "run", spy)
    audio.loudness_series(sample_video, 5)
    vid.render(sample_video, tmp_path / "o.mp4", 1, 2, layout="blur-pad")
    ff = [(c, kw) for c, kw in calls if c[0] in ("ffmpeg", "ffprobe")]
    assert ff
    for cmd, kw in ff:
        assert kw.get("stdin") is subprocess.DEVNULL
        if cmd[0] == "ffmpeg":
            assert "-nostdin" in cmd


def test_worker_crash_becomes_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPER_WORKER_TEST_CRASH", "1")
    with pytest.raises(errors.ClipperError) as e:
        transcribe.transcribe_isolated(tmp_path / "x.mp4", tmp_path / "out.json")
    assert e.value.stage == "transcribe" and "simulated native crash" in str(e.value)
    assert "Fix:" in str(e.value)


def test_worker_timeout_becomes_clear_error(tmp_path, monkeypatch):
    def boom(*a, **kw):
        raise subprocess.TimeoutExpired(cmd="x", timeout=1)

    monkeypatch.setattr(subprocess, "run", boom)
    with pytest.raises(errors.ClipperError) as e:
        transcribe.transcribe_isolated(tmp_path / "x.mp4", tmp_path / "out.json")
    assert "prepare the transcriber" in str(e.value)


def test_download_hints():
    assert "COOKIES" in errors.download_hint("ERROR: Sign in to confirm you're not a bot")
    assert "Deno" in errors.download_hint("Requested format is not available")
    assert "Gyan.FFmpeg" in errors.download_hint("ffmpeg not found")
    assert "doctor" in errors.download_hint("something odd")


def test_safe_wrapper_gives_stage_fix_and_logs(clipper_home):
    @server.safe
    def failing_tool(job: str) -> dict:
        raise ValueError()

    from mcp.server.mcpserver.exceptions import ToolError

    with pytest.raises(ToolError) as e:  # ToolError text reaches Claude; other exceptions are hidden
        failing_tool(job="j")
    msg = str(e.value)
    assert "[failing_tool failed] ValueError" in msg and "Fix:" in msg
    assert "ValueError" in errors.log_path().read_text(encoding="utf-8")


def test_doctor_reports_checks():
    report = doctor.run()
    names = {c["check"]: c for c in report["checks"]}
    assert names["ffmpeg"]["status"] == "ok"
    assert names["javascript runtime (YouTube downloads)"]["status"] == "ok"
    assert names["youtube solver scripts"]["status"] == "ok"
    assert names["transcription (faster-whisper)"]["status"] == "ok", names["transcription (faster-whisper)"]
    assert "summary" in report


def test_check_fails_when_audio_cannot_be_decoded(monkeypatch):
    """An incompatible PyAV imports fine and only breaks on decode; the doctor must notice."""
    import faster_whisper

    from clipper_mcp import transcribe_worker

    def broken(*a, **kw):
        raise TypeError("open() got an unexpected keyword argument 'metadata_errors'")

    monkeypatch.setattr(faster_whisper, "decode_audio", broken)
    out = transcribe_worker.check()
    assert out["ok"] is False and "metadata_errors" in out["error"]


def test_youtube_captions_used_for_transcript_and_render(sample_video):
    """A YouTube job with captions: transcript needs no download; render burns the caption words."""
    job = "youtube-TESTID"
    d = job_dir(job)
    save_json(d / "info.json", {"id": "TESTID", "job": job, "platform": "youtube", "title": "t",
                                "channel": "Someone", "duration": 120, "source": "https://youtu.be/TESTID",
                                "heatmap": [], "chapters": []})
    words = [{"start": 40 + i * 0.5, "end": 40.4 + i * 0.5, "word": w}
             for i, w in enumerate("chat clip that right now he actually did it".split())]
    save_json(d / "captions.json", {"source": "youtube_auto_captions", "words": words})
    tr = pipeline.transcript(job, 39, 46)
    assert tr["source"] == "youtube_auto_captions" and tr["word_count"] == 9 and tr["lines"]
    # pretend the window was downloaded (no network in tests)
    save_json(d / "sections.json", [{"id": "full", "start": 0.0, "end": 120.0, "file": str(sample_video)}])
    clip = pipeline.render_clip(job, 39, 46, hook="He did it", name="cap-test", credit="@someone")
    assert (clip["width"], clip["height"]) == (1080, 1920)
    assert clip["transcript"].startswith("chat clip that")
