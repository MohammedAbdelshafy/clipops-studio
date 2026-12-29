"""Thumbnail A/B pack (round 2 #5): 3 candidate frames + headline options.

Frames extracted full-resolution PNG (quality-first) at spread timestamps;
graceful reported skips. Per-platform size metadata included.
"""
from __future__ import annotations

from pathlib import Path
import time

PLATFORM_SIZES = {"reels": (1080, 1920), "tiktok": (1080, 1920),
                  "shorts": (1080, 1920), "square": (1080, 1080),
                  "landscape": (1280, 720)}  # YouTube thumbnail standard


def candidate_times(duration, count=3):
    if duration <= 0:
        return [0.0]
    fractions = [0.1, 0.5, 0.85][:count] if count <= 3 else \
        [i / (count + 1) for i in range(1, count + 1)]
    return [round(duration * f, 3) for f in fractions]


def build_thumbnail_pack(video, out_dir, *, duration, headlines=(),
                         platforms=("reels", "landscape")):
    from clipops_delivery_pack import extract_thumbnail
    started = time.perf_counter()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    frames, skipped = [], []
    for i, at in enumerate(candidate_times(float(duration)), 1):
        dest = out_dir / f"{Path(video).stem}-thumb-{i}.png"
        got = extract_thumbnail(video, dest, at_seconds=at)
        if got:
            frames.append({"file": dest.name, "at_seconds": at})
        else:
            skipped.append(dest.name)
    return {"frames": frames, "skipped": skipped,
            "headlines": list(headlines)[:5],
            "platform_sizes": {p: PLATFORM_SIZES[p] for p in platforms
                               if p in PLATFORM_SIZES},
            "seconds": round(time.perf_counter() - started, 3)}
