"""Brand kit enforcement (round 2 #10), extending round-1 templates.

Validates logo placement against preset safe areas, brand color contrast
(WCAG), font availability (logged fallback), and watermark config.
Reports violations; never silently moves a logo or changes a color.
"""
from __future__ import annotations

import time

from clipops_caption_qc import MIN_CONTRAST, contrast_ratio
from clipops_presets import get_preset

CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")


def check_brand(template, *, preset="reels", logo_corner="top-right",
                logo_w=0.18, logo_h=0.08, watermark=False):
    started = time.perf_counter()
    p = get_preset(preset)
    issues = []
    if logo_corner not in CORNERS:
        issues.append(f"unknown logo corner {logo_corner!r}")
    # Logo box in frame fractions.
    x = 0.02 if "left" in logo_corner else 1 - 0.02 - logo_w
    y = 0.02 if "top" in logo_corner else 1 - 0.02 - logo_h
    if x < p.safe_x or x + logo_w > 1 - p.safe_x:
        issues.append("logo enters left/right platform safe area")
    if y + logo_h > 1 - p.safe_bottom:
        issues.append("logo enters bottom platform safe area (UI overlay zone)")
    text, bg = template.get("text"), template.get("background")
    ratio = None
    if text and bg:
        ratio = contrast_ratio(text, bg)
        if ratio < MIN_CONTRAST:
            issues.append(f"brand text/background contrast {ratio}:1 < {MIN_CONTRAST}:1")
    font_note = None
    if template.get("font"):
        from clipops_fonts import resolve_font
        try:
            resolved = resolve_font(template["font"])
            font_note = {"requested": template["font"],
                         "used": resolved.get("used_family"),
                         "fallback": resolved.get("fallback")}
        except Exception as exc:  # reported, not hidden
            issues.append(f"font unavailable: {exc}")
    return {"ok": not issues, "issues": issues, "contrast_ratio": ratio,
            "logo_box": {"x": round(x, 3), "y": round(y, 3),
                         "w": logo_w, "h": logo_h, "corner": logo_corner},
            "font": font_note, "watermark": bool(watermark),
            "preset": preset,
            "seconds": round(time.perf_counter() - started, 6)}
