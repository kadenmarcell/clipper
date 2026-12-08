"""Full pipeline on a local file: signals -> ranking -> (cached) transcript -> rendered clip."""
import pytest

from clipper_mcp import creators, pipeline
from clipper_mcp.render import video as vid
from clipper_mcp.workspace import job_dir, save_json


def _fake_transcript(job):
    words = []
    t = 30.0
    for i, w in enumerate("bro there is no way he just hit that shot chat clip it right now".split() * 4):
        words.append({"start": t, "end": t + 0.35, "word": w})
        t += 0.45
    save_json(job_dir(job) / "sections" / "full.words.json",
              {"language": "en", "segments": [{"start": 30.0, "end": t, "text": "bro there is no way..."}],
               "words": words})


def test_pipeline_local_file(sample_video):
    info = pipeline.info_summary(pipeline.video_info(str(sample_video)))
    job = info["job"]
    assert info["platform"] == "local" and info["duration_seconds"] == pytest.approx(120, abs=1)

    sig = pipeline.collect_signals(job)
    assert sig["signals_collected"] == ["audio"]

    ranked = pipeline.rank(job, top_n=2, clip_seconds=30, min_gap_seconds=30)["moments"]
    peaks = sorted(m["peak"] for m in ranked)
    assert 38 <= peaks[0] <= 46 and 93 <= peaks[1] <= 100

    _fake_transcript(job)
    tr = pipeline.transcript(job, 30, 50)
    assert tr["word_count"] > 10 and tr["lines"]

    m = ranked[0]
    clip = pipeline.render_clip(job, m["start"], m["end"], hook="He actually hit it 😳",
                                credit="@teststreamer", name="test-clip")
    assert (clip["width"], clip["height"]) == (1080, 1920)
    assert clip["duration"] == pytest.approx(30, abs=0.5)
    assert "warning" in clip  # permission unknown -> warned
    assert vid.probe(clip_path := __import__("pathlib").Path(clip["file"]))["has_audio"]

    for layout in ("center-crop", "stack"):
        c = pipeline.render_clip(job, 40, 46, layout=layout, name=f"t-{layout}", captions=False)
        assert (c["width"], c["height"]) == (1080, 1920)


def test_denied_creator_refused(sample_video):
    info = pipeline.video_info(str(sample_video))
    creators.upsert_creator("nope", permission_status="denied", aliases=[info["title"]])
    # local files have no channel; simulate one
    info["channel"] = info["title"]
    save_json(job_dir(info["job"]) / "info.json", info)
    with pytest.raises(PermissionError):
        pipeline.render_clip(info["job"], 0, 5, captions=False)
