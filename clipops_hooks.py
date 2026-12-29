"""Hook variants generator (round 2 #1): rule-based, no LLM/API needed.

Builds 5 ranked opening hooks from a transcript. Heuristics only: questions,
numbers, strong verbs, and the transcript's own strongest sentence. Works
fully offline; an optional local-model callable may re-rank but is never
required.
"""
from __future__ import annotations

import re
import time

_STRONG = ("stop", "never", "always", "secret", "mistake", "wrong", "free",
           "fast", "easy", "proven", "warning", "avoid", "save", "grow")
_SENT = re.compile(r"[^.!?؟]+[.!?؟]?")


def _sentences(text):
    return [s.strip() for s in _SENT.findall(str(text)) if len(s.strip()) > 12]


def _score(sentence):
    low = sentence.lower()
    score = 0.0
    if "?" in sentence or "؟" in sentence:
        score += 3
    if re.search(r"\d", sentence):
        score += 2.5
    score += sum(1.5 for w in _STRONG if re.search(rf"\b{w}\b", low))
    if 30 <= len(sentence) <= 90:
        score += 1.5
    elif len(sentence) > 140:
        score -= 2
    return score


def generate_hooks(transcript, *, topic="", count=5, reranker=None):
    """Return {hooks:[{text, style, score}], seconds, method}.

    Styles: question, number, warning, curiosity, direct. Every hook is
    derived from transcript content/topic; nothing is invented as fact —
    templates frame the topic, they do not add claims.
    """
    started = time.perf_counter()
    sentences = _sentences(transcript)
    ranked = sorted(sentences, key=_score, reverse=True)
    best = ranked[0] if ranked else ""
    subject = (topic or (best[:60].rstrip(" .!?") if best else "this")).strip()
    number_sent = next((s for s in ranked if re.search(r"\d", s)), "")
    question_sent = next((s for s in ranked if "?" in s or "؟" in s), "")
    candidates = [
        ("question", question_sent or f"Want to get {subject} right?"),
        ("number", number_sent or f"3 things about {subject} nobody tells you"),
        ("warning", f"Stop doing {subject} the hard way"),
        ("curiosity", f"Nobody talks about this side of {subject}"),
        ("direct", best or f"Here is {subject}, step by step"),
        ("mistake", f"The {subject} mistake costing you time"),
        ("result", f"How to fix {subject} today"),
    ]
    hooks, seen = [], set()
    for style, text in candidates:
        text = " ".join(str(text).split()).strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            hooks.append({"text": text[:120], "style": style,
                          "score": round(_score(text) + (2 if style in
                                   ("question", "number") else 0), 2)})
    hooks.sort(key=lambda h: h["score"], reverse=True)
    hooks = hooks[:max(1, count)]
    if reranker is not None:  # optional local model; failure never blocks
        try:
            hooks = list(reranker(hooks))[:max(1, count)]
        except Exception:
            pass
    return {"hooks": hooks, "method": "rule-based heuristics (offline)",
            "seconds": round(time.perf_counter() - started, 6)}
