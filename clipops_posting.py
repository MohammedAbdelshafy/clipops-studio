"""Posting pack per platform (round 2 #6).

Title, description, hashtags, first/pinned comment, posting-window note.
Windows are general guidance only — labelled as such, never a performance
guarantee. Nothing is posted; this is copy for the founder/client.
"""
from __future__ import annotations

import re
import time

WINDOWS = {  # general guidance, audience-dependent
    "reels": "Weekdays 11:00-13:00 or 19:00-21:00 audience-local",
    "tiktok": "Weekdays 18:00-22:00 audience-local",
    "shorts": "Weekdays 12:00-15:00 audience-local",
    "landscape": "Weekdays 14:00-16:00 audience-local",
}
LIMITS = {"reels": 2200, "tiktok": 2200, "shorts": 100, "landscape": 5000}


def _tags(topic, keywords):
    words = re.findall(r"[\w\u0600-\u06FF]+", f"{topic} {' '.join(keywords)}")
    seen, tags = set(), []
    for w in words:
        tag = "#" + w.lower()
        if len(w) > 2 and tag not in seen:
            seen.add(tag)
            tags.append(tag)
    return tags[:12]


def build_posting_pack(platform, *, title, hook="", topic="", keywords=(),
                       cta="Follow for more"):
    if platform not in WINDOWS:
        raise ValueError(f"unknown platform {platform!r}")
    started = time.perf_counter()
    title = " ".join(str(title).split())[:LIMITS[platform] if platform == "shorts" else 100]
    tags = _tags(topic or title, keywords)
    description = "\n".join(x for x in [hook, cta, " ".join(tags)] if x)
    return {"platform": platform, "title": title,
            "description": description[:LIMITS[platform]],
            "hashtags": tags,
            "first_comment": f"{cta} — full breakdown in the video.",
            "pinned_comment": hook or title,
            "posting_window": WINDOWS[platform],
            "window_note": "general guidance only, not a performance guarantee",
            "seconds": round(time.perf_counter() - started, 6)}
