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
    "arabic_rtl": ("Geeza Pro", 54, "&H00FFFFFF", "&H00000000", -1, 3, 260),
}


def _ass_time(seconds):
    seconds = max(0.0, float(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _escape_ass(text):
    """Neutralise ASS override syntax in caption text.

    Braces start override blocks (e.g. {\\pos(...)}) and backslash starts
    escapes; unescaped transcript text could move/resize captions or break
    rendering. libass renders \\{ and \\} literally.
    """
    return (str(text).replace("\\", "\\\\")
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
    for cue in cues:
        text = _escape_ass(cue["text"]).replace("\n", r"\N")
        if style == "karaoke" and cue.get("words"):
            parts = []
            for w in cue["words"]:
                centis = max(1, int((float(w["end"]) - float(w["start"])) * 100))
                parts.append(r"{\k%d}%s" % (centis, _escape_ass(w["word"])))
            text = " ".join(parts)
        lines.append(f"Dialogue: 0,{_ass_time(cue['start'])},"
                     f"{_ass_time(cue['end'])},ClipOps,{text}")
    return "\n".join(lines) + "\n"
