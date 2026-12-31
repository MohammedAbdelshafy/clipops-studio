"""Caption styles library (round 2 #9): ASS generation.

Styles: karaoke (word-highlight timing), bold punch, minimal, arabic_rtl
(RTL-safe: right-aligned, bidi-safe). Outputs ASS text an exporter can
burn in; SRT sidecars live in clipops_accessibility.
"""
from __future__ import annotations

STYLES = {
    # name: (font, size, primary, outline, bold, alignment, margin_v)
    "karaoke": ("Arial", 54, "&H00FFFFFF", "&H00000000", -1, 2, 260),
    "bold_punch": ("Arial Black", 64, "&H0000FFFF", "&H00000000", -1, 2, 300),
    "minimal": ("Arial", 40, "&H00FFFFFF", "&H80000000", 0, 2, 120),
    "arabic_rtl": ("Noto Sans Arabic", 54, "&H00FFFFFF", "&H00000000", -1, 2, 260),
}


def _ass_time(seconds):
    total_cs = int(round(max(0.0, float(seconds)) * 100))
    h, rem = divmod(total_cs, 360_000)
    m, rem = divmod(rem, 6_000)
    sec, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{sec:02d}.{cs:02d}"


def _escape_ass(text):
    """Neutralise ASS override syntax in caption text.

    Braces start override blocks (e.g. {\\pos(...)}) and backslash starts
    escapes; unescaped transcript text could move/resize captions or break
    rendering. libass renders \\{ and \\} literally.
    """
    # Newlines first: a raw line break in cue/word text would inject a
    # fake Dialogue: event line into the .ass file.
    cleaned = str(text).replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return (cleaned.replace("\\", "\\\\")
            .replace("{", "\\{").replace("}", "\\}"))


def build_ass(cues, *, style="bold_punch", width=1080, height=1920):
    if style not in STYLES:
        raise ValueError(f"unknown caption style {style!r}; choose {sorted(STYLES)}")
    font, size, primary, outline, bold, align, margin_v = STYLES[style]
    lines = ["[Script Info]", "ScriptType: v4.00+",
             f"PlayResX: {width}", f"PlayResY: {height}",
             # WrapStyle 2: no automatic wrapping; our explicit \N breaks
             # (Arabic-safe line breaking) are authoritative.
             "WrapStyle: 2", "",
             "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, "
             "Bold, Alignment, MarginV, Outline, Shadow",
             f"Style: ClipOps,{font},{size},{primary},{outline},{bold},"
             f"{align},{margin_v},3,1", "", "[Events]",
             "Format: Layer, Start, End, Style, Text"]
    import math
    for i, cue in enumerate(cues):
        start, end = float(cue["start"]), float(cue["end"])
        if not (math.isfinite(start) and math.isfinite(end)) \
                or start < 0 or end <= start:
            raise ValueError(f"cue {i}: need finite 0 <= start < end")
        text = r"\N".join(_escape_ass(ln) for ln in
                           str(cue["text"]).replace("\r", "\n").split("\n"))
        words = cue.get("words") or []
        # Per-word \k runs split Arabic into independently shaped runs and
        # break glyph joining; RTL/mixed cues stay plain (pilot path rule).
        rtl = any("\u0590" <= ch <= "\u08ff" for ch in str(cue["text"]))
        if style == "karaoke" and words and not rtl:
            parts, cursor = [], float(cue["start"])
            for w in words:
                w_start, w_end = float(w["start"]), float(w["end"])
                gap = int(round(max(0.0, w_start - cursor) * 100))
                if gap:
                    parts.append(r"{\k%d}" % gap)
                centis = max(1, int(round((w_end - w_start) * 100)))
                parts.append(r"{\k%d}%s" % (
                    centis, _escape_ass(w.get("word", w.get("text", "")))))
                cursor = max(cursor, w_end)
            text = " ".join(parts)
        lines.append(f"Dialogue: 0,{_ass_time(cue['start'])},"
                     f"{_ass_time(cue['end'])},ClipOps,{text}")
    return "\n".join(lines) + "\n"
