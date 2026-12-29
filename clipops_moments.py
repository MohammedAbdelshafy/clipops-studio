"""Make 3 clips from a long video (round 2 #12): heuristic proposals.

Scores transcript windows by word density, questions, numbers, and strong
keywords; drafts 3 non-overlapping vertical clip proposals with hooks.
Heuristics, labelled as such — a human picks the final cuts.
"""
from __future__ import annotations

import re
import time

from clipops_hooks import generate_hooks

_KEYWORDS = ("secret", "mistake", "never", "always", "free", "save",
             "warning", "result", "step", "how", "why")


def _window_score(cues):
    text = " ".join(str(c["text"]) for c in cues)
    words = len(text.split())
    duration = max(1.0, float(cues[-1]["end"]) - float(cues[0]["start"]))
    score = words / duration  # density = energy proxy
    # Bonuses normalized per 15s so longer windows don't win by accumulation.
    bonus = 2 * text.count("?") + 1.5 * len(re.findall(r"\d+", text))
    low = text.lower()
    bonus += sum(1.0 for k in _KEYWORDS if re.search(rf"\b{k}\b", low))
    score += bonus / max(1.0, duration / 15)
    return round(score, 3)


def propose_clips(cues, *, count=3, min_seconds=15, max_seconds=60):
    started = time.perf_counter()
    cues = sorted(cues, key=lambda c: float(c["start"]))
    windows = []
    for i, cue in enumerate(cues):
        start = float(cue["start"])
        for j in range(i, len(cues)):
            group = cues[i:j + 1]
            length = float(group[-1]["end"]) - start
            if length > max_seconds:
                break
            if length < min_seconds:
                continue
            # Prefer ~30s clips: slight penalty far from target length.
            score = _window_score(group) - abs(length - 30) * 0.02
            windows.append({"start": round(start, 3),
                            "end": round(float(group[-1]["end"]), 3),
                            "score": round(score, 3),
                            "text": " ".join(str(c["text"]) for c in group)})
    windows.sort(key=lambda w: w["score"], reverse=True)
    picked = []
    for w in windows:
        if any(w["start"] < p["end"] and w["end"] > p["start"] for p in picked):
            continue
        hooks = generate_hooks(w["text"], count=1)["hooks"]
        picked.append({**w, "hook": hooks[0]["text"] if hooks else "",
                       "format": "vertical 1080x1920 proposal"})
        if len(picked) >= count:
            break
    picked.sort(key=lambda w: w["start"])
    return {"clips": picked,
            "method": "heuristics: word density + questions + numbers + keywords",
            "seconds": round(time.perf_counter() - started, 6)}
