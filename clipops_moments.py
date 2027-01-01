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
# Egyptian/MSA hook words (heuristic only; matched as whole words).
_AR_KEYWORDS = ("سر", "غلطة", "خطأ", "ازاي", "إزاي", "ليه", "لازم", "مهم",
                "نتيجة", "تحذير", "أبدا", "أبداً", "دايما", "دائماً", "مجاني",
                "وفر", "خطوة", "ازاى", "علشان", "عشان", "خلي بالك")
_SENTENCE_END = (".", "!", "?", "؟", "…", "。")


def _window_score(cues):
    text = " ".join(str(c["text"]) for c in cues)
    words = len(text.split())
    duration = max(1.0, float(cues[-1]["end"]) - float(cues[0]["start"]))
    score = words / duration  # density = energy proxy
    # Bonuses normalized per 15s so longer windows don't win by accumulation.
    bonus = 2 * (text.count("?") + text.count("؟")) \
        + 1.5 * len(re.findall(r"[\d٠-٩]+", text))
    low = text.lower()
    bonus += sum(1.0 for k in _KEYWORDS if re.search(rf"\b{k}\b", low))
    bonus += sum(1.0 for k in _AR_KEYWORDS
                 if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text))
    score += bonus / max(1.0, duration / 15)
    return round(score, 3)


def _signals(text):
    """Human-readable reasons a window scored well (explainability)."""
    reasons = []
    questions = text.count("?") + text.count("؟")
    if questions:
        reasons.append(f"{questions} question(s) — hook/curiosity signal")
    numbers = len(re.findall(r"[\d٠-٩]+", text))
    if numbers:
        reasons.append(f"{numbers} number(s) — concrete/specific claim")
    low = text.lower()
    hits = [k for k in _KEYWORDS if re.search(rf"\b{k}\b", low)]
    hits += [k for k in _AR_KEYWORDS
             if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text)]
    if hits:
        reasons.append("strong words: " + ", ".join(hits[:6]))
    words = len(text.split())
    if words:
        reasons.append(f"{words} words of spoken content")
    return reasons or ["steady speech density"]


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
            # Sentence-boundary protection: prefer windows that start after
            # a sentence ends (or at the first cue) and end on a sentence
            # end, so clips do not cut meaning mid-sentence.
            starts_clean = i == 0 or str(cues[i - 1]["text"]).rstrip() \
                .endswith(_SENTENCE_END)
            ends_clean = str(group[-1]["text"]).rstrip().endswith(_SENTENCE_END)
            score += (0.35 if starts_clean else -0.35) \
                + (0.35 if ends_clean else -0.35)
            windows.append({"start": round(start, 3),
                            "end": round(float(group[-1]["end"]), 3),
                            "score": round(score, 3),
                            "starts_on_sentence": starts_clean,
                            "ends_on_sentence": ends_clean,
                            "text": " ".join(str(c["text"]) for c in group)})
    rejected, _seen_rejected = [], set()
    for w in windows:
        if len(w["text"].split()) >= 5:
            continue
        bucket = (round(w["start"]), round(w["end"]))
        if bucket in _seen_rejected:
            continue
        _seen_rejected.add(bucket)
        rejected.append({"start": w["start"], "end": w["end"],
                         "reason": "near-empty transcript window"})
    windows = [w for w in windows if len(w["text"].split()) >= 5]
    windows.sort(key=lambda w: w["score"], reverse=True)
    top = windows[0]["score"] if windows else 0.0
    picked = []
    for w in windows:
        if any(w["start"] < p["end"] and w["end"] > p["start"] for p in picked):
            continue
        arabic = sum(1 for ch in w["text"] if "\u0600" <= ch <= "\u06ff") > 10
        if arabic:
            # Never dress an Arabic clip in an invented English template:
            # hook/title come from the source words themselves.
            hook = re.split(r"(?<=[.!?؟])\s+", w["text"].strip())[0][:90]
        else:
            hooks = generate_hooks(w["text"], count=1)["hooks"]
            hook = hooks[0]["text"] if hooks else ""
        excerpt = w["text"][:240]
        picked.append({**w, "hook": hook,
                       "rank": len(picked) + 1,
                       "title": (hook or excerpt[:60]).strip(),
                       "reason": "; ".join(_signals(w["text"])),
                       "reasons": _signals(w["text"]),
                       # Relative confidence within this transcript only —
                       # NOT a viral/engagement prediction.
                       "relative_score": round(max(0.0, min(1.0,
                                           w["score"] / top)), 3) if top > 0 else 0.0,
                       "excerpt": excerpt,
                       "confidence": None,
                       "score_components": {
                           "window_score": w["score"],
                           "boundary_bonus": (0.35 if w["starts_on_sentence"] else -0.35)
                           + (0.35 if w["ends_on_sentence"] else -0.35)},
                       "editable": True,
                       "status": "pending" if (w["starts_on_sentence"]
                                               and w["ends_on_sentence"])
                       else "needs_review",
                       "reject_reason": "" if (w["starts_on_sentence"]
                                              and w["ends_on_sentence"])
                       else "boundary may cut a sentence — review edges",
                       "format": "vertical 1080x1920 proposal"})
        if len(picked) >= count:
            break
    # Keep rank order (best first); start time is in each clip for timeline use.
    return {"clips": picked, "rejected": rejected[:10],
            "method": "heuristics: word density + questions (EN/AR) + numbers "
                      "+ EN/AR keywords + sentence-boundary protection; "
                      "confidence is relative within this transcript, not a "
                      "viral prediction",
            "seconds": round(time.perf_counter() - started, 6)}


def rank_clips(clips, *, min_confidence=0.0, status=None):
    """Filter/re-rank proposed clips (approve/reject workflow helper)."""
    rows = [c for c in clips
            if float(c.get("relative_score", c.get("confidence") or 0)) >= min_confidence
            and (status is None or c.get("status", "pending") == status)]
    return sorted(rows, key=lambda c: float(c.get("score", 0)), reverse=True)
