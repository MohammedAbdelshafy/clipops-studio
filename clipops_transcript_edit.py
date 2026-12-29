"""Transcript-based editing (round 2 #7): delete words -> keep ranges.

Pure logic: given word timings and deleted word indexes (or time ranges),
produce the keep-range cut list an exporter can apply. Adjacent keeps are
merged; tiny slivers are dropped and reported, never silently kept.
"""
from __future__ import annotations

import time

MIN_KEEP = 0.12  # seconds; shorter fragments sound broken


def keep_ranges(words, *, delete_indexes=(), delete_ranges=(),
                min_keep=MIN_KEEP):
    started = time.perf_counter()
    words = sorted(words, key=lambda w: float(w["start"]))
    deleted = set(delete_indexes)
    ranges = [(float(a), float(b)) for a, b in delete_ranges]
    kept_words = []
    for i, w in enumerate(words):
        start, end = float(w["start"]), float(w["end"])
        if i in deleted or any(start < b and end > a for a, b in ranges):
            continue
        kept_words.append(w)
    merged = []
    for w in kept_words:
        start, end = float(w["start"]), float(w["end"])
        if merged and start - merged[-1]["end"] < 0.35:
            merged[-1]["end"] = round(end, 3)
            merged[-1]["text"] += " " + str(w["word"])
        else:
            merged.append({"start": round(start, 3), "end": round(end, 3),
                           "text": str(w["word"])})
    dropped = [r for r in merged if r["end"] - r["start"] < min_keep]
    merged = [r for r in merged if r["end"] - r["start"] >= min_keep]
    return {"keep": merged, "dropped_slivers": dropped,
            "kept_seconds": round(sum(r["end"] - r["start"] for r in merged), 3),
            "seconds": round(time.perf_counter() - started, 6)}
