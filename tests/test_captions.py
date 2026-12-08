import re

from clipper_mcp.render import captions as cap

WORDS = [
    {"start": 0.0, "end": 0.3, "word": "no"},
    {"start": 0.3, "end": 0.6, "word": "way"},
    {"start": 0.6, "end": 0.9, "word": "he"},
    {"start": 0.9, "end": 1.2, "word": "actually"},
    {"start": 1.2, "end": 1.5, "word": "did"},
    {"start": 1.5, "end": 1.8, "word": "it!"},
    {"start": 3.0, "end": 3.4, "word": "chat"},
]


def test_chunking_rules():
    chunks = cap.chunk_words(WORDS, cap.CaptionStyle(max_words=3))
    texts = [[w["word"] for w in c] for c in chunks]
    assert texts == [["no", "way", "he"], ["actually", "did", "it!"], ["chat"]]


def test_ass_has_one_event_per_word_and_valid_times():
    ass = cap.build_ass(WORDS, 5.0, hook="He actually did it", credit="@streamer")
    events = [l for l in ass.splitlines() if l.startswith("Dialogue: 0,")]
    assert len(events) == len(WORDS)
    for e in events:
        a, b = re.match(r"Dialogue: 0,([\d:.]+),([\d:.]+)", e).groups()
        assert a < b
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    assert "HE ACTUALLY DID IT" not in ass  # hook keeps its own casing
    assert ",Hook,," in ass and ",Credit,,0,0,0,,@streamer" in ass
    assert "{\\c&H001AE1FF" in ass  # highlight colour FFE11A in ASS BGR


def test_words_outside_clip_dropped_and_braces_escaped():
    words = [{"start": -1, "end": -0.5, "word": "before"}, {"start": 1, "end": 1.2, "word": "{evil}"},
             {"start": 9, "end": 9.5, "word": "after"}]
    ass = cap.build_ass(words, 5.0)
    assert "BEFORE" not in ass and "AFTER" not in ass
    assert "(EVIL)" in ass and "{EVIL}" not in ass


def test_emoji_stripped_from_burned_text():
    ass = cap.build_ass(WORDS, 5.0, hook="He did it 😳🔥", credit="🎥 @streamer")
    assert "😳" not in ass and "🎥" not in ass and "He did it" in ass
