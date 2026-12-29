"""Arabic/English bilingual captions (round 2 #17).

Dual-track cue merging (Arabic line + English line), RTL shaping checks:
Arabic-script detection, bidi control character warnings, line-length and
dialect-safe break rules (never break after a conjunction/preposition
clitic). Pure logic; rendering uses the arabic_rtl caption style.
"""
from __future__ import annotations

import re
import time

_ARABIC = re.compile(r"[\u0600-\u06FF]")
_BIDI_CONTROLS = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# Words that should not end a line (they bind to what follows).
_NO_BREAK_AFTER = {"و", "في", "من", "إلى", "على", "أن", "ما", "لا", "the", "a", "to", "of"}
MAX_LINE = 42


def is_arabic(text):
    letters = [c for c in str(text) if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if _ARABIC.match(c)) / len(letters) > 0.4


def check_rtl(cues):
    issues = []
    for i, cue in enumerate(cues):
        text = str(cue.get("text", ""))
        if _BIDI_CONTROLS.search(text):
            issues.append({"index": i, "kind": "bidi_control_chars",
                           "detail": "strip LRM/RLM/embedding controls; "
                                     "renderer handles direction"})
        for line in text.split("\n"):
            if len(line) > MAX_LINE:
                issues.append({"index": i, "kind": "line_too_long",
                               "detail": f"{len(line)} chars > {MAX_LINE}"})
            words = line.split()
            if words and words[-1].strip(".,!?؟") in _NO_BREAK_AFTER:
                issues.append({"index": i, "kind": "bad_break",
                               "detail": f"line ends with binding word "
                                         f"{words[-1]!r}"})
    return {"ok": not issues, "issues": issues, "checked": len(cues)}


def merge_bilingual(primary, secondary):
    """Pair cues by overlap; output text = primary line + secondary line,
    direction flagged per cue. Unpaired cues pass through, reported."""
    started = time.perf_counter()
    merged, unpaired = [], 0
    for cue in primary:
        start, end = float(cue["start"]), float(cue["end"])
        match = next((s for s in secondary
                      if float(s["start"]) < end and float(s["end"]) > start),
                     None)
        if match is None:
            unpaired += 1
            text = str(cue["text"])
        else:
            text = f"{cue['text']}\n{match['text']}"
        merged.append({"start": start, "end": end, "text": text,
                       "rtl": is_arabic(str(cue["text"]))})
    return {"cues": merged, "unpaired": unpaired,
            "rtl_check": check_rtl(merged),
            "seconds": round(time.perf_counter() - started, 6)}
