"""Silence + filler removal proposals (round 2 #3). Proposal only.

Detects long pauses between word timings and filler words (English +
common Arabic fillers) and proposes tighten cuts with before/after
duration. Never destructive: the editor approves every cut.
"""
from __future__ import annotations

import re
import time

FILLERS = {"um", "uh", "er", "erm", "hmm", "like", "يعني", "اه", "آه", "امم"}
MAX_PAUSE = 0.8        # keep pauses up to this; tighten beyond it
KEEP_PAUSE = 0.25      # breath room left after tightening


def _clean(word):
    return re.sub(r"[^\w\u0600-\u06FF]", "", str(word).lower())


def propose_tighten(words, *, max_pause=MAX_PAUSE, keep_pause=KEEP_PAUSE):
    """words: [{word,start,end}]. Returns {cuts, duration_before,
    duration_after, saved_seconds, seconds}."""
    started = time.perf_counter()
    words = sorted(words, key=lambda w: float(w["start"]))
    cuts = []
    for prev, nxt in zip(words, words[1:]):
        gap = float(nxt["start"]) - float(prev["end"])
        if gap > max_pause:
            cuts.append({"start": round(float(prev["end"]) + keep_pause, 3),
                         "end": round(float(nxt["start"]), 3),
                         "kind": "pause",
                         "detail": f"tighten {gap:.2f}s pause to {keep_pause}s"})
    for w in words:
        if _clean(w["word"]) in FILLERS:
            cuts.append({"start": round(float(w["start"]), 3),
                         "end": round(float(w["end"]), 3), "kind": "filler",
                         "detail": f"filler word {w['word']!r}"})
    cuts.sort(key=lambda c: c["start"])
    before = (float(words[-1]["end"]) - float(words[0]["start"])) if words else 0.0
    saved = sum(c["end"] - c["start"] for c in cuts)
    return {"cuts": cuts, "duration_before": round(before, 3),
            "duration_after": round(max(0.0, before - saved), 3),
            "saved_seconds": round(saved, 3), "proposal_only": True,
            "seconds": round(time.perf_counter() - started, 6)}
