import subprocess
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def clipper_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPER_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory) -> Path:
    """120 s 1920x1080 test video. Audio: quiet tone, with loud bursts at 40-44 s and 95-98 s."""
    out = tmp_path_factory.mktemp("media") / "sample_stream.mp4"
    vol = "if(between(t,40,44)+between(t,95,98),0.9,0.03)"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=120",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=120",
         "-filter_complex", f"[1:a]volume='{vol}':eval=frame[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
         "-c:a", "aac", "-shortest", str(out)],
        check=True,
    )
    return out
