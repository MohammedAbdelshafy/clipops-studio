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
    if any(k in low for k in ("vertical", "9:16", "رأسي", "عمودي", "ريلز")):
        ops.append({"op": "aspect_ratio", "value": "9:16", "width": 1080,
                    "height": 1920})
    elif "square" in low or "مربع" in low:
        ops.append({"op": "aspect_ratio", "value": "1:1", "width": 1080,
                    "height": 1080})
    elif "landscape" in low or "16:9" in low:
        ops.append({"op": "aspect_ratio", "value": "16:9", "width": 1920,
                    "height": 1080})

    if any(k in low for k in ("arabic caption", "arabic subtitle",
                              "ترجمة عربي", "كابشن عربي", "تعليق عربي")):
        ops.append({"op": "captions", "language": "ar", "style": "arabic_rtl",
                    "rtl": True})
    elif "caption" in low or "subtitle" in low or "كابشن" in low:
        ops.append({"op": "captions", "language": "auto", "style": "bold_punch"})
    if any(k in low for k in ("center", "centre", "speaker centered",
                              "المتحدث في النص", "وسّط", "وسط الشاشة")):
        ops.append({"op": "reframe", "mode": "speaker_centered"})
    if any(k in low for k in ("remove silence", "tighten", "شيل السكوت",
                              "احذف الصمت")):
        ops.append({"op": "tighten", "proposal_only": True})
    if "export" in low or "صدّر" in low or "صدر" in low:
        approved_only = any(k in low for k in ("approved", "المعتمدة",
                                               "الموافق عليها"))
        ops.append({"op": "export", "formats": ["mp4", "srt", "vtt"],
                    "approved_only": approved_only,
                    "requires_approval": True})
    if not ops:
        unparsed.append(raw)
    return {"instruction": raw, "operations": ops, "unparsed": unparsed,
            "executes": False,
            "note": "Plan only — review/edit each operation; nothing renders, "
                    "exports, or publishes without human approval.",
            "seconds": round(time.perf_counter() - started, 6)}
