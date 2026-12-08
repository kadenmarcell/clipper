"""Build an ASS subtitle file: word-timed captions (active word highlighted), a hook title,
and a creator credit — laid out for 1080x1920 inside TikTok / Shorts safe zones."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

W, H = 1080, 1920


@dataclass
class CaptionStyle:
    font: str = "Arial Black"
    size: int = 82
    primary: str = "FFFFFF"        # RRGGBB
    highlight: str = "FFE11A"      # active word color
    outline: str = "000000"
    outline_width: int = 6
    shadow: int = 2
    uppercase: bool = True
    max_words: int = 3
    max_chunk_seconds: float = 1.8
    gap_break: float = 0.6
    pop: bool = True               # slight scale-up on the active word
    margin_v: int = 640            # px from bottom — keeps captions above TikTok's caption/UI area
    hook_size: int = 66
    hook_seconds: float = 3.0
    credit_size: int = 38
    extra: dict = field(default_factory=dict)


def _ass_color(rrggbb: str, alpha: int = 0) -> str:
    rrggbb = rrggbb.lstrip("#")
    r, g, b = rrggbb[0:2], rrggbb[2:4], rrggbb[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+")


def strip_emoji(text: str) -> str:
    """libass can't draw colour emoji (they render as mono glyphs) — keep emoji for the post text."""
    return re.sub(r"\s{2,}", " ", _EMOJI.sub("", text)).strip()


def _esc(text: str) -> str:
    return text.replace("\\", "⧵").replace("{", "(").replace("}", ")").replace("\n", " ")


def chunk_words(words: list[dict], style: CaptionStyle) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            too_long = w["end"] - cur[0]["start"] > style.max_chunk_seconds
            if len(cur) >= style.max_words or gap > style.gap_break or too_long:
                chunks.append(cur)
                cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w["word"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def _wrap_hook(text: str, max_chars: int = 22) -> str:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return r"\N".join(_esc(l) for l in lines[:3])


def build_ass(words: list[dict], duration: float, hook: str = "", credit: str = "",
              style: CaptionStyle | None = None) -> str:
    """words: [{start, end, word}] with times relative to the clip start."""
    st = style or CaptionStyle()
    words = [w for w in words if w["end"] > 0 and w["start"] < duration]
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{st.font},{st.size},{_ass_color(st.primary)},{_ass_color(st.highlight)},{_ass_color(st.outline)},{_ass_color('000000', 0x80)},1,0,0,0,100,100,0,0,1,{st.outline_width},{st.shadow},2,90,90,{st.margin_v},1
Style: Hook,{st.font},{st.hook_size},{_ass_color('000000')},{_ass_color('000000')},{_ass_color('FFFFFF')},{_ass_color('FFFFFF')},1,0,0,0,100,100,0,0,3,18,0,8,80,80,250,1
Style: Credit,Arial,{st.credit_size},{_ass_color('FFFFFF', 0x30)},{_ass_color('FFFFFF')},{_ass_color('000000', 0x40)},{_ass_color('000000', 0x80)},1,0,0,0,100,100,0,0,1,3,0,8,60,60,140,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    hook, credit = strip_emoji(hook), strip_emoji(credit)
    if credit:
        lines.append(f"Dialogue: 1,{_ts(0)},{_ts(duration)},Credit,,0,0,0,,{_esc(credit)}")
    if hook:
        hook_end = min(duration, st.hook_seconds)
        lines.append(
            f"Dialogue: 2,{_ts(0)},{_ts(hook_end)},Hook,,0,0,0,,{{\\fad(0,200)}}{_wrap_hook(hook)}"
        )
    hi = _ass_color(st.highlight)
    base = _ass_color(st.primary)
    for chunk in chunk_words(words, st):
        texts = [(w["word"].upper() if st.uppercase else w["word"]) for w in chunk]
        for i, w in enumerate(chunk):
            start = max(0.0, w["start"])
            end = chunk[i + 1]["start"] if i + 1 < len(chunk) else w["end"] + 0.15
            end = min(end, duration)
            if end <= start:
                continue
            parts = []
            for j, t in enumerate(texts):
                if j == i:
                    pop = r"\fscx112\fscy112" if st.pop else ""
                    parts.append(f"{{\\c{hi}{pop}}}{_esc(t)}{{\\c{base}\\fscx100\\fscy100}}")
                else:
                    parts.append(_esc(t))
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Caption,,0,0,0,,{' '.join(parts)}")
    return header + "\n".join(lines) + "\n"
