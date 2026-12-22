"""B-roll / cutaway suggestions (round 2 #2).

Flags dead-air and long talking-head-only stretches from transcript cue
timing (plus optional scene-cut timestamps) and suggests a cutaway, zoom,
or punch-in. Suggestions only — nothing is edited automatically.
"""
from __future__ import annotations

import time

DEAD_AIR_SECONDS = 2.0
TALKING_HEAD_SECONDS = 8.0


def suggest_broll(cues, *, scene_cuts=(), duration=None):
    """cues: [{start,end,text}]. scene_cuts: timestamps of visual cuts.
    Returns {suggestions:[{start,end,kind,detail}], seconds}."""
    started = time.perf_counter()
    cues = sorted(cues, key=lambda c: float(c["start"]))
    cuts = sorted(float(c) for c in scene_cuts)
    suggestions = []
    # Dead air between cues.
    for prev, nxt in zip(cues, cues[1:]):
        gap_start, gap_end = float(prev["end"]), float(nxt["start"])
        if gap_end - gap_start >= DEAD_AIR_SECONDS:
            suggestions.append({
                "start": round(gap_start, 3), "end": round(gap_end, 3),
                "kind": "dead_air",
                "detail": f"{gap_end-gap_start:.1f}s silence: cutaway or tighten"})
    # Long stretches with speech but no visual cut.
    bounds = [0.0] + cuts + ([float(duration)] if duration else
                             [float(cues[-1]["end"])] if cues else [0.0])
    for seg_start, seg_end in zip(bounds, bounds[1:]):
        if seg_end - seg_start < TALKING_HEAD_SECONDS:
            continue
        spoken = [c for c in cues
                  if float(c["end"]) > seg_start and float(c["start"]) < seg_end]
        if not spoken:
            continue
        mid = (seg_start + seg_end) / 2
        suggestions.append({
            "start": round(seg_start, 3), "end": round(seg_end, 3),
            "kind": "talking_head",
            "detail": (f"{seg_end-seg_start:.0f}s without a visual cut: add "
                       f"B-roll or punch-in zoom near {mid:.1f}s")})
    suggestions.sort(key=lambda s: s["start"])
    return {"suggestions": suggestions,
            "seconds": round(time.perf_counter() - started, 6)}
