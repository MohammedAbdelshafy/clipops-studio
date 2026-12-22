"""Caption QC pass (enhancement 5): legibility checks before export.

Flags long lines, fast reading speed, safe-area overlap (when geometry is
given) and low text/background contrast (WCAG ratio). Pure functions, fast
enough to run on every export; returns a structured report.
"""
from __future__ import annotations

import time

MAX_CHARS_PER_LINE = 42
MAX_LINES = 2
MAX_CHARS_PER_SECOND = 20.0   # comfortable adult reading speed ceiling
MIN_CONTRAST = 4.5            # WCAG AA for normal text


def _luminance(hex_color):
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError("color must be #RRGGBB")
    channels = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(fg, bg):
    lo, hi = sorted((_luminance(fg), _luminance(bg)))
    return round((hi + 0.05) / (lo + 0.05), 2)


def check_captions(cues, *, preset=None, text_color=None, background_color=None):
    """cues: iterable of {start, end, text} (+ optional x/y/w/h fractions).
    Returns {ok, issues:[{index, kind, detail}], checked, seconds}."""
    started = time.perf_counter()
    issues = []
    cues = list(cues)
    for i, cue in enumerate(cues):
        text = str(cue.get("text", "")).strip()
        start, end = float(cue["start"]), float(cue["end"])
        duration = end - start
        if duration <= 0:
            issues.append({"index": i, "kind": "bad_timing",
                           "detail": f"end {end} <= start {start}"})
            continue
        lines = text.split("\n") or [""]
        if len(lines) > MAX_LINES:
            issues.append({"index": i, "kind": "too_many_lines",
                           "detail": f"{len(lines)} lines > {MAX_LINES}"})
        for line in lines:
            if len(line) > MAX_CHARS_PER_LINE:
                issues.append({"index": i, "kind": "line_too_long",
                               "detail": f"{len(line)} chars > {MAX_CHARS_PER_LINE}: {line[:50]!r}"})
        cps = len(text.replace("\n", " ")) / duration
        if cps > MAX_CHARS_PER_SECOND:
            issues.append({"index": i, "kind": "too_fast",
                           "detail": f"{cps:.1f} chars/sec > {MAX_CHARS_PER_SECOND}"})
        if preset is not None and all(k in cue for k in ("x", "y", "w", "h")):
            if cue["x"] < preset.safe_x or cue["x"] + cue["w"] > 1 - preset.safe_x:
                issues.append({"index": i, "kind": "safe_area_x",
                               "detail": "caption enters left/right platform safe area"})
            if cue["y"] + cue["h"] > 1 - preset.safe_bottom:
                issues.append({"index": i, "kind": "safe_area_bottom",
                               "detail": "caption enters bottom platform safe area (UI overlay zone)"})
    if text_color and background_color:
        ratio = contrast_ratio(text_color, background_color)
        if ratio < MIN_CONTRAST:
            issues.append({"index": None, "kind": "low_contrast",
                           "detail": f"contrast {ratio}:1 < {MIN_CONTRAST}:1 "
                                     f"({text_color} on {background_color})"})
    return {"ok": not issues, "issues": issues, "checked": len(cues),
            "seconds": round(time.perf_counter() - started, 6)}
