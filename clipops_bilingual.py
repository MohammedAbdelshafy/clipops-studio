"""Arabic/English bilingual captions (round 2 #17).

Dual-track cue merging (Arabic line + English line), RTL shaping checks:
Arabic-script detection, bidi control character warnings, line-length and
dialect-safe break rules (never break after a conjunction/preposition
clitic). Pure logic; rendering uses the arabic_rtl caption style.
"""
from __future__ import annotations

import re
import time
import unicodedata

_ARABIC = re.compile(r"[\u0600-\u06FF]")
_BIDI_CONTROLS = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# Words that should not end a line (they bind to what follows).
_NO_BREAK_AFTER = {"و", "في", "من", "إلى", "الى", "على", "علي", "أن", "ان", "ما", "لا",
                   "عشان", "علشان", "بس", "يعني", "لما", "قبل", "the", "a", "to", "of"}
_PUNCT = ".,!?؟،؛:»)\"'"
MAX_LINE = 42


def visual_len(text):
    """Length ignoring combining marks (Arabic diacritics are zero-width)."""
    return sum(1 for ch in str(text) if not unicodedata.combining(ch))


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
            if visual_len(line) > MAX_LINE:
                issues.append({"index": i, "kind": "line_too_long",
                               "detail": f"{visual_len(line)} visual chars > {MAX_LINE}"})
            words = line.split()
            if words and words[-1].strip(_PUNCT) in _NO_BREAK_AFTER:
                issues.append({"index": i, "kind": "bad_break",
                               "detail": f"line ends with binding word "
                                         f"{words[-1]!r}"})
    return {"ok": not issues, "issues": issues, "checked": len(cues)}


def strip_bidi_controls(text):
    """Remove embedded bidi controls; the renderer owns direction."""
    return _BIDI_CONTROLS.sub("", str(text))


def wrap_caption(text, *, max_line=MAX_LINE, max_lines=2):
    """Wrap one caption into <=max_lines lines, aiming for <=max_line
    chars per line (overflow text is appended to the last line, which
    may then exceed max_line — check_rtl flags it; nothing is dropped).

    Never ends a line with a binding word (و/في/من/the/to...) when an
    alternative break exists, and strips bidi controls first. Words longer
    than max_line are kept whole on their own line (never split mid-word,
    which would break Arabic glyph joining). Returns the wrapped string;
    overflow beyond max_lines is appended to the last line so no text is
    silently dropped — check_rtl will flag it as line_too_long.
    """
    words = strip_bidi_controls(text).split()
    if not words:
        return ""
    lines, current = [], ""
    for idx, word in enumerate(words):
        candidate = f"{current} {word}".strip()
        if visual_len(candidate) <= max_line or not current:
            current = candidate
            continue
        # Breaking here would end the line with current's last word; if it
        # binds to what follows, pull it to the next line instead.
        parts = current.split()
        if len(parts) > 1 and parts[-1].strip(_PUNCT) in _NO_BREAK_AFTER:
            lines.append(" ".join(parts[:-1]))
            current = f"{parts[-1]} {word}"
        else:
            lines.append(current)
            current = word
        if len(lines) >= max_lines:
            rest = " ".join(words[idx + 1:])
            current = f"{current} {rest}".strip() if rest else current
            break
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return "\n".join(lines)


def wrap_cues(cues, *, max_line=MAX_LINE, max_lines=2):
    """Return copies of cues with wrapped, bidi-clean text + RTL flag."""
    out = []
    for cue in cues:
        text = wrap_caption(cue.get("text", ""), max_line=max_line,
                            max_lines=max_lines)
        out.append({**cue, "text": text, "rtl": is_arabic(text)})
    return {"cues": out, "rtl_check": check_rtl(out)}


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
