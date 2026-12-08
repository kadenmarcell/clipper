import numpy as np

from clipper_mcp import scoring
from clipper_mcp.signals import chat, clips, heatmap


def _noise(n, seed=0):
    return np.random.default_rng(seed).random(n) * 0.2


def test_single_signal_peak_found():
    n = 3600
    s = _noise(n)
    s[1200:1210] += 5
    m = scoring.rank_moments({"audio": s}, n, top_n=1, clip_seconds=40)
    assert abs(m[0]["peak"] - 1205) <= 4
    assert m[0]["start"] < 1205 < m[0]["end"]
    assert m[0]["end"] - m[0]["start"] == 40


def test_min_gap_and_order():
    n = 3600
    s = _noise(n)
    s[500:505] += 3
    s[530:535] += 4   # too close to 500 -> suppressed
    s[2000:2005] += 6
    m = scoring.rank_moments({"audio": s}, n, top_n=3, min_gap=90)
    peaks = [x["peak"] for x in m]
    assert abs(peaks[0] - 2002) <= 4
    assert abs(peaks[1] - 532) <= 6
    assert all(abs(a - b) > 90 for i, a in enumerate(peaks) for b in peaks[i + 1:])


def test_chat_lag_is_corrected():
    n = 1800
    rate = _noise(n, 1)
    rate[907:915] += 50   # chat reacts ~7 s after the moment at ~900
    m = scoring.rank_moments({"chat_rate": rate}, n, top_n=1)
    assert 898 <= m[0]["peak"] <= 908


def test_signals_agree_beats_single_spike():
    n = 3600
    heat, aud = _noise(n, 2), _noise(n, 3)
    heat[1000:1030] += 1.0
    aud[1010:1015] += 1.0
    aud[3000:3003] += 1.5  # loud but nobody rewatched it
    m = scoring.rank_moments({"heatmap": heat, "audio": aud}, n, top_n=2)
    assert 995 <= m[0]["peak"] <= 1035
    assert set(m[0]["signals"]) == {"heatmap", "audio"}


def test_skip_intro_and_empty():
    n = 600
    s = _noise(n)
    s[10:15] += 9
    s[400:405] += 3
    m = scoring.rank_moments({"audio": s}, n, top_n=1, skip_intro=120)
    assert abs(m[0]["peak"] - 402) <= 4
    assert scoring.rank_moments({"audio": np.zeros(n)}, n) == []


def test_heatmap_series():
    s = heatmap.heatmap_series([{"start_time": 0, "end_time": 10, "value": 0.2},
                                {"start_time": 10, "end_time": 20, "value": 1.0}], 20)
    assert s[5] == 0.2 and s[15] == 1.0


def test_chat_hype_scoring():
    assert chat.hype_score("KEKW KEKW") >= 2
    assert chat.hype_score("CLIP IT") >= 1
    assert chat.hype_score("LMAOOOOO") > chat.hype_score("ok")
    assert chat.hype_score("what time is the stream tomorrow") == 0
    rate, hype = chat.chat_series([{"time": 3.2, "text": "lol"}, {"time": 3.9, "text": "hi"}], 10)
    assert rate[3] == 2 and hype[3] >= 1


def test_clips_series_weights_views():
    s = clips.clips_series([{"offset": 10, "duration": 20, "views": 10000},
                            {"offset": 100, "duration": 20, "views": 5}], 200)
    assert s[15] > s[105] > 0
