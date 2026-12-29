"""Watermarked preview vs clean final (round 2 #15).

Preview renders carry a visible watermark; finals are clean by default
and watermarking a final requires explicit opt-in. Command builder only;
quality settings come from round-1 presets, unchanged.
"""
from __future__ import annotations


def watermark_filter(text="PREVIEW", *, opacity=0.35, fontsize=48):
    safe = str(text).replace("'", "").replace(":", " ")[:40] or "PREVIEW"
    return (f"drawtext=text='{safe}':fontsize={fontsize}:"
            f"fontcolor=white@{opacity}:x=(w-text_w)/2:y=h*0.45:"
            "shadowcolor=black@0.5:shadowx=2:shadowy=2")


def render_plan(profile, *, watermark_text="PREVIEW",
                watermark_final=False):
    """Return {watermark: bool, filter: str|None, note}. Final is clean
    unless watermark_final=True is passed explicitly."""
    if profile not in ("final", "preview"):
        raise ValueError("profile must be final or preview")
    apply = profile == "preview" or watermark_final
    return {"profile": profile, "watermark": apply,
            "filter": watermark_filter(watermark_text) if apply else None,
            "note": ("watermarked preview; final delivered clean"
                     if profile == "preview" else
                     "CLEAN final (no watermark)" if not apply else
                     "final watermarked by explicit opt-in")}
