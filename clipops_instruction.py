"""Natural-language edit instruction -> structured, editable operations.

Local deterministic parser (no AI provider, no network). It only *plans*:
every operation is returned for human review/approval and nothing here
renders, exports, publishes, or modifies a project. Unrecognised parts are
reported in ``unparsed`` instead of being guessed.
"""
from __future__ import annotations

import re
import time

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _num(text):
    return int(text.translate(_AR_DIGITS))


_NEGATORS = ("do not", "don't", "dont", "not ", "no ", "never", "without",
             "بدون", "لا ", "مش ", "من غير")


def _negated(low, keywords):
    """True when a keyword is preceded (within ~24 chars) by a negator,
    e.g. 'do not export', 'no captions', 'بدون ترجمة'."""
    for kw in keywords:
        idx = low.find(kw)
        while idx != -1:
            window = low[max(0, idx - 24):idx]
            if any(n in window for n in _NEGATORS):
                return True
            idx = low.find(kw, idx + 1)
    return False


def parse_instruction(text):
    """Parse EN/AR editing instructions into a structured plan dict."""
    started = time.perf_counter()
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("Describe the edit, e.g. 'find the strongest 10 "
                         "moments, 30-60 second vertical clips, Arabic "
                         "captions, export approved clips'")
    low = raw.lower()
    ops, unparsed = [], []

    count = None
    m = re.search(r"(?:strongest|best|top|أقوى|افضل|أفضل)\s+(\d+|[٠-٩]+)", low) \
        or re.search(r"(?:find|make|create|طلع|اعمل|هات)\D{0,20}?(\d+|[٠-٩]+)"
                     r"\s*(?:moments|clips|لحظات|كليبات|مقاطع)", low)
    if m:
        count = max(1, min(30, _num(m.group(1))))
    if count or any(k in low for k in ("moment", "clip", "لحظ", "مقطع", "كليب")):
        ops.append({"op": "discover_clips", "count": count or 3,
                    "requires_approval": True})

    dur = re.search(r"(\d+|[٠-٩]+)\s*[-–إلىto]+\s*(\d+|[٠-٩]+)\s*"
                    r"(?:s|sec|second|ثانية|ثواني)", low)
    if dur:
        lo, hi = sorted((_num(dur.group(1)), _num(dur.group(2))))
        ops.append({"op": "duration_range", "min_seconds": max(3, lo),
                    "max_seconds": min(600, hi)})
    if any(k in low for k in ("vertical", "9:16", "رأسي", "عمودي", "ريلز")) \
            and not _negated(low, ("vertical", "9:16", "رأسي", "عمودي")):
        ops.append({"op": "aspect_ratio", "value": "9:16", "width": 1080,
                    "height": 1920})
    elif "square" in low or "مربع" in low:
        ops.append({"op": "aspect_ratio", "value": "1:1", "width": 1080,
                    "height": 1080})
    elif "landscape" in low or "16:9" in low:
        ops.append({"op": "aspect_ratio", "value": "16:9", "width": 1920,
                    "height": 1080})

    captions_negated = _negated(low, ("caption", "subtitle", "كابشن", "ترجمة"))
    if captions_negated:
        ops.append({"op": "captions", "language": "none",
                    "note": "negated in instruction — no captions planned"})
    elif any(k in low for k in ("arabic caption", "arabic subtitle",
                              "ترجمة عربي", "كابشن عربي", "تعليق عربي")):
        ops.append({"op": "captions", "language": "ar", "style": "arabic_rtl",
                    "rtl": True})
    elif "caption" in low or "subtitle" in low or "كابشن" in low:
        ops.append({"op": "captions", "language": "auto", "style": "bold_punch"})
    if not _negated(low, ("center", "centre")) and any(k in low for k in ("center", "centre", "speaker centered",
                              "المتحدث في النص", "وسّط", "وسط الشاشة")):
        ops.append({"op": "reframe", "mode": "speaker_centered"})
    if not _negated(low, ("tighten",)) and any(k in low for k in ("remove silence", "tighten", "شيل السكوت",
                              "احذف الصمت")):
        ops.append({"op": "tighten", "proposal_only": True})
    if ("export" in low or "صدّر" in low or "صدر" in low) \
            and not _negated(low, ("export", "صدّر", "صدر")):
        approved_only = any(k in low for k in ("approved", "المعتمدة",
                                               "الموافق عليها"))
        ops.append({"op": "export", "formats": ["mp4", "srt", "vtt"],
                    "approved_only": approved_only,
                    "requires_approval": True})
    _KNOWN = ("moment", "clip", "strongest", "best", "top", "second", "sec",
              "vertical", "square", "landscape", "9:16", "16:9", "caption",
              "subtitle", "center", "centre", "tighten", "silence",
              "export", "approved", "لحظ", "مقطع", "كليب", "أقوى", "ثانية",
              "رأسي", "عمودي", "مربع", "ترجمة", "كابشن", "تصدير", "صدّر",
              "صدر", "المعتمدة")
    for clause in re.split(r"[,;،]|\band\b|\bthen\b", raw):
        clause = clause.strip()
        if clause and not any(k in clause.lower() for k in _KNOWN) \
                and not re.search(r"\d", clause):
            unparsed.append(clause)
    if not ops and not unparsed:
        unparsed.append(raw)
    return {"instruction": raw, "operations": ops, "unparsed": unparsed,
            "executes": False,
            "note": "Plan only — review/edit each operation; nothing renders, "
                    "exports, or publishes without human approval.",
            "seconds": round(time.perf_counter() - started, 6)}
