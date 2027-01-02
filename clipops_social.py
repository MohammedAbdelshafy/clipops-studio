"""Social + Meta intelligence and looping (2026-12-31 round).

Local-first, plan/dry-run only: nothing is published, no platform API is
called, no media or transcript leaves the machine. Platform specs are
data with a named source and check date; anything without a published
source is labelled heuristic/unverified. Scores are heuristics for
editorial review — never reach/viral predictions or causal claims.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import shutil
import subprocess
import time
from pathlib import Path

from clipops_bilingual import is_arabic, strip_bidi_controls, wrap_caption
from clipops_hooks import generate_hooks
from clipops_media_guard import MEDIA_INPUT_OPTIONS

CHECKED = "2026-12-31"
# Sources checked 2026-12-31 (secondary write-ups quoting the platforms'
# own guides; see docs/CLIPOPS_SOCIAL_META_LOOPING_2026-12-31.md).
_META_SRC = {"name": "Meta Ads Guide safe-zone (14% top / 35% bottom / 6% sides), "
                     "via hypesonic.com summary updated 2026-12-02",
             "url": "https://www.hypesonic.com/ad-specs/meta-reels-safe-zone",
             "checked": CHECKED, "verified": True}
_TIKTOK_SRC = {"name": "TikTok In-Feed safe-zone template measured at 1080x1920 "
                       "(top 240 / bottom 660 / sides 120, right rail 300), "
                       "via gmb-club.com updated 2026-12-23",
               "url": "https://gmb-club.com/en/blog/tiktok-video-size",
               "checked": CHECKED, "verified": True}
_SHORTS_SRC = {"name": "YouTube Help three-minute Shorts rule (square/vertical, "
                       "<=180s), via hookvox.com updated 2026-12-23; YouTube "
                       "publishes no safe-zone numbers — margins heuristic",
               "url": "https://hookvox.com/en/guides/youtube-shorts-size-and-length",
               "checked": CHECKED, "verified": True}

PROFILES = {
    "instagram_reels": {
        "label": "Instagram Reels", "aspect": "9:16", "width": 1080,
        "height": 1920,
        "recommended_resolution": "1080x1920 organic; Meta ads guide lists 1440x2560",
        "duration": {"min_s": 3, "max_s": 1200,
                     "note": "long Reels exist; >180s reported as not "
                             "recommended to new audiences (secondary source)",
                     "sweet_spot_s": [15, 90]},
        "safe_zone": {"top": 0.14, "bottom": 0.35, "left": 0.06, "right": 0.06,
                      "right_rail": 0.16},
        "caption": {"max_chars": 2200, "placement_y": 0.60, "max_lines": 2,
                    "note": "burn captions in; end last line above bottom "
                            "safe line (y<=0.65 of height)"},
        "cover": "1080x1920 cover; keep cover text inside safe zone and "
                 "centred so profile-grid cropping keeps it readable (guidance)",
        "hashtag_cap": 8, "source": _META_SRC},
    "facebook_reels": {
        "label": "Facebook Reels", "aspect": "9:16", "width": 1080,
        "height": 1920,
        "recommended_resolution": "1080x1920; Meta ads guide lists 1440x2560",
        "duration": {"min_s": 3, "max_s": None,
                     "note": "reported no min/max since 2025-06 (secondary "
                             "source); short-form guidance still applies",
                     "sweet_spot_s": [15, 90]},
        "safe_zone": {"top": 0.14, "bottom": 0.35, "left": 0.06, "right": 0.06,
                      "right_rail": 0.16},
        "caption": {"max_chars": 2200, "placement_y": 0.60, "max_lines": 2,
                    "note": "Facebook Reels ads do not auto-caption per Meta "
                            "summary — burn captions in inside the safe box"},
        "cover": "1080x1920 cover; text inside safe zone (guidance)",
        "hashtag_cap": 8, "source": _META_SRC},
    "tiktok": {
        "label": "TikTok", "aspect": "9:16", "width": 1080, "height": 1920,
        "recommended_resolution": "1080x1920",
        "duration": {"min_s": 3, "max_s": None,
                     "note": "account-dependent (3/5/10 min posting; longer "
                             "uploads reported) — check the account limit",
                     "sweet_spot_s": [15, 60]},
        "safe_zone": {"top": round(240 / 1920, 4), "bottom": round(660 / 1920, 4),
                      "left": round(120 / 1080, 4), "right": round(120 / 1080, 4),
                      "right_rail": round(300 / 1080, 4)},
        "caption": {"max_chars": 2200, "placement_y": 0.60, "max_lines": 2,
                    "note": "caption limit reports conflict (2200 vs 4000); "
                            "2200 used conservatively — unverified"},
        "cover": "pick a cover frame with face/subject clear of bottom "
                 "caption block and right rail (guidance)",
        "hashtag_cap": 5, "source": _TIKTOK_SRC},
    "youtube_shorts": {
        "label": "YouTube Shorts", "aspect": "9:16", "width": 1080,
        "height": 1920,
        "recommended_resolution": "1080x1920 (1080p ceiling reported)",
        "duration": {"min_s": 3, "max_s": 180,
                     "note": "square/vertical and <=180s counts as a Short; "
                             ">180s becomes regular video",
                     "sweet_spot_s": [15, 60]},
        "safe_zone": {"top": 0.10, "bottom": 0.30, "left": 0.08, "right": 0.08,
                      "right_rail": 0.15, "heuristic": True},
        "caption": {"max_chars": 100, "placement_y": 0.60, "max_lines": 2,
                    "note": "100 chars is the title budget used by the "
                            "existing posting pack; description is longer"},
        "cover": "9:16 thumbnail where the account allows custom Shorts "
                 "thumbnails; text inside heuristic safe zone",
        "hashtag_cap": 3, "source": _SHORTS_SRC},
}
ALIASES = {"reels": "instagram_reels", "instagram": "instagram_reels",
           "facebook": "facebook_reels", "fb": "facebook_reels",
           "shorts": "youtube_shorts", "youtube": "youtube_shorts"}


def get_profile(name):
    key = ALIASES.get(str(name).lower(), str(name).lower())
    try:
        return key, PROFILES[key]
    except KeyError:
        raise ValueError(f"unknown platform {name!r}; choose from "
                         f"{sorted(PROFILES)}") from None


def validate_clip_plan(platform, *, width=1080, height=1920, duration_s=None,
                       caption_y=None, caption_lines=2, has_captions=True,
                       hook_at_s=0.0, text_margins=None):
    """Validate a clip plan against a platform profile. Warnings, not gates:
    a human decides. text_margins = fractions actually kept clear."""
    key, p = get_profile(platform)
    warnings = []

    def warn(code, severity, message):
        warnings.append({"code": code, "severity": severity, "message": message})

    if height <= 0 or width <= 0:
        warn("bad_dimensions", "error", "width/height must be positive")
    elif abs(width / height - 9 / 16) > 0.02:
        warn("aspect", "warning",
             f"{width}x{height} is not 9:16; {p['label']} will crop or pad it")
    if (width, height) != (p["width"], p["height"]):
        warn("resolution", "info",
             f"profile export is {p['width']}x{p['height']} "
             f"({p['recommended_resolution']})")
    if duration_s is not None:
        d = p["duration"]
        if duration_s < d["min_s"]:
            warn("too_short", "warning", f"{duration_s}s under {d['min_s']}s minimum guidance")
        if d["max_s"] and duration_s > d["max_s"]:
            warn("too_long", "error",
                 f"{duration_s}s exceeds {p['label']} limit {d['max_s']}s — {d['note']}")
        lo, hi = d["sweet_spot_s"]
        if not lo <= duration_s <= hi:
            warn("duration_guidance", "info",
                 f"{duration_s}s outside heuristic sweet spot {lo}-{hi}s "
                 "(guidance only, not a platform rule)")
    if not has_captions:
        warn("no_captions", "warning",
             "no burned captions planned; muted autoplay viewers lose the message")
    if caption_lines > p["caption"]["max_lines"]:
        warn("caption_lines", "warning",
             f"{caption_lines} caption lines > {p['caption']['max_lines']} guidance")
    if caption_y is not None:
        bottom_line = 1 - p["safe_zone"]["bottom"]
        if caption_y > bottom_line:
            warn("caption_in_safe_zone_violation", "warning",
                 f"caption baseline y={caption_y:.2f} is inside the bottom "
                 f"UI zone (keep <= {bottom_line:.2f} of height)")
        if caption_y < p["safe_zone"]["top"]:
            warn("caption_too_high", "warning",
                 "caption baseline is inside the top UI zone")
    if text_margins:
        for edge in ("top", "bottom", "left", "right"):
            need = p["safe_zone"][edge]
            have = text_margins.get(edge)
            if have is not None and have < need:
                warn(f"safe_zone_{edge}", "warning",
                     f"{edge} margin {have:.2f} < profile {need:.2f}; "
                     "text/logos may sit under platform UI")
    if hook_at_s is not None and hook_at_s > 3:
        warn("late_hook", "warning",
             f"hook lands at {hook_at_s}s; heuristic guidance is a hook "
             "inside the first ~3s (not a platform rule)")
    return {"platform": key, "label": p["label"], "ok":
            not any(w["severity"] == "error" for w in warnings),
            "warnings": warnings, "profile": p,
            "note": "validation against sourced specs + labelled heuristics; "
                    "not a reach/performance prediction"}


# --- posting pack v2 ------------------------------------------------------
_CTA_EN = ("Follow for the next part", "Save this for later",
           "Comment your take below", "Share this with someone who needs it")
_CTA_AR = ("تابعنا للجزء الجاي", "احفظ الفيديو عشان ترجعله",
           "اكتب رأيك في التعليقات", "شارك الفيديو مع حد ممكن يستفيد")
_BROAD = {"instagram_reels": ["#reels", "#viralvideo"],
          "facebook_reels": ["#reels", "#facebookreels"],
          "tiktok": ["#fyp", "#tiktok"],
          "youtube_shorts": ["#shorts"]}
_WORD = re.compile(r"[\w\u0600-\u06FF]+")


def _hashtag_sets(platform, topic, keywords, locale):
    cap = PROFILES[platform]["hashtag_cap"]
    words = _WORD.findall(f"{topic} {' '.join(keywords)}")
    niche, seen = [], set()
    for w in words:
        tag = "#" + w.lower()
        if len(w) > 2 and tag not in seen:
            seen.add(tag)
            niche.append(tag)
    broad = [t for t in _BROAD.get(platform, []) if t not in seen]
    local = []
    if locale:
        for part in re.split(r"[,/]", str(locale)):
            part = part.strip().replace(" ", "")
            if len(part) > 2:
                local.append("#" + part.lower())
    # Cap the combined set; niche first (most specific), then local, broad.
    combined = (niche + local + broad)[:cap]
    return {"niche": niche[:cap], "local": local, "broad": broad,
            "combined": combined, "cap": cap,
            "note": "capped heuristic set; no claim about tag performance "
                    "or banned tags — review before posting"}


def _cover_text(hook, title):
    source = hook or title
    words = strip_bidi_controls(source).split()
    return " ".join(words[:4])[:40]


def build_social_pack(*, title, transcript="", topic="", keywords=(),
                      cta="", locale="", platforms=None, duration_s=None,
                      width=1080, height=1920, has_captions=True):
    """Per-platform posting variants EN + Arabic. Arabic copy comes from
    Arabic source words when present; otherwise a generic CTA-only Arabic
    template flagged needs_review (no invented claims, no fake translation).
    Nothing is posted."""
    started = time.perf_counter()
    keys = [get_profile(p)[0] for p in (platforms or PROFILES)]
    arabic_source = is_arabic(transcript) or is_arabic(title)
    hooks = generate_hooks(transcript, topic=topic, count=3)["hooks"] \
        if transcript.strip() else []
    if arabic_source and transcript.strip():
        hook_line = re.split(r"(?<=[.!?؟])\s+", transcript.strip())[0][:120]
    else:
        hook_line = hooks[0]["text"] if hooks else str(title)[:120]
    cta_en = cta or _CTA_EN[0]
    variants = {}
    for key in keys:
        p = PROFILES[key]
        tags = _hashtag_sets(key, topic or title, keywords, locale)
        caption_en = "\n".join(x for x in
                               [hook_line, cta_en, " ".join(tags["combined"])] if x)
        if arabic_source:
            ar_body = hook_line if is_arabic(hook_line) else str(title)
            caption_ar = "\n".join([wrap_caption(ar_body, max_lines=3),
                                    _CTA_AR[0], " ".join(tags["combined"])])
            ar_status = "from Arabic source words; human review still required"
        else:
            caption_ar = "\n".join(["شاهد الفيديو كامل وشاركنا رأيك في التعليقات",
                                    _CTA_AR[0], " ".join(tags["combined"])])
            ar_status = ("generic Arabic CTA template only — no Arabic source "
                         "text; needs translation/human review before use")
        variants[key] = {
            "label": p["label"], "hook_line": hook_line,
            "hook_variants": hooks,
            "caption_en": caption_en[:p["caption"]["max_chars"]],
            "caption_ar": caption_ar[:max(p["caption"]["max_chars"], 2200)]
            if key != "youtube_shorts" else caption_ar[:2200],
            "caption_ar_status": ar_status,
            "cta_variants_en": list(_CTA_EN), "cta_variants_ar": list(_CTA_AR),
            "hashtags": tags,
            "first_comment_en": f"{cta_en} — full breakdown in the video.",
            "first_comment_ar": "التفاصيل الكاملة في الفيديو — اكتب رأيك في التعليقات.",
            "cover_text": _cover_text(hook_line, title),
            "cover_guidance": p["cover"],
            "caption_placement": p["caption"],
            "validation": validate_clip_plan(
                key, width=width, height=height, duration_s=duration_s,
                caption_y=p["caption"]["placement_y"],
                has_captions=has_captions),
        }
    return {"variants": variants, "arabic_source": arabic_source,
            "posted": False,
            "note": "copy pack only — nothing posted; heuristics, no reach "
                    "or algorithm claims",
            "seconds": round(time.perf_counter() - started, 6)}


# --- performance feedback loop (manual metrics, local learning) -----------
_ALIASES = {"platform": ("platform",), "clip": ("clip", "clip_id", "title", "id"),
            "views": ("views",), "likes": ("likes",),
            "comments": ("comments",), "shares": ("shares",),
            "saves": ("saves", "saved"),
            "watch_through": ("watch_through", "watch_through_pct",
                              "retention", "avg_watch_pct"),
            "hook_type": ("hook_type", "hook"),
            "duration_s": ("duration_s", "duration", "length_s")}
MIN_SAMPLE = 10


def _num(value):
    try:
        out = float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def parse_metrics_csv(text):
    """Parse manually exported metrics. Returns (rows, errors)."""
    reader = csv.DictReader(io.StringIO(str(text or "")))
    if not reader.fieldnames:
        return [], ["empty CSV: header row required "
                    "(platform,clip,views,likes,comments,shares,saves)"]
    field_map = {}
    lowered = {str(f).strip().lower(): f for f in reader.fieldnames if f}
    for canonical, names in _ALIASES.items():
        for name in names:
            if name in lowered:
                field_map[canonical] = lowered[name]
                break
    missing = [c for c in ("platform", "views") if c not in field_map]
    if missing:
        return [], [f"missing required column(s): {', '.join(missing)}"]
    rows, errors = [], []
    for i, raw in enumerate(reader, start=2):
        views = _num(raw.get(field_map["views"]))
        if views is None or views < 0:
            errors.append(f"line {i}: views missing/invalid — row skipped")
            continue
        row = {"platform": str(raw.get(field_map["platform"], "")).strip().lower(),
               "clip": str(raw.get(field_map.get("clip", ""), "") or "").strip(),
               "views": views,
               "hook_type": str(raw.get(field_map.get("hook_type", ""), "")
                                or "unknown").strip().lower() or "unknown",
               "duration_s": _num(raw.get(field_map.get("duration_s", "")))}
        for col in ("likes", "comments", "shares", "saves", "watch_through"):
            row[col] = _num(raw.get(field_map.get(col, "")))
        rows.append(row)
    return rows, errors


def _duration_bucket(seconds):
    if seconds is None:
        return "unknown"
    for limit, label in ((15, "0-15s"), (30, "15-30s"), (60, "30-60s"),
                         (90, "60-90s")):
        if seconds <= limit:
            return label
    return "90s+"


def _aggregate(rows, key_fn):
    groups = {}
    for row in rows:
        groups.setdefault(key_fn(row), []).append(row)
    out = {}
    for name, group in groups.items():
        views = sum(r["views"] for r in group)
        engage = sum(sum(r[c] or 0 for c in
                         ("likes", "comments", "shares", "saves"))
                     for r in group)
        watch = [r["watch_through"] for r in group
                 if r["watch_through"] is not None]
        out[name] = {
            "n": len(group), "views": views,
            "mean_views": round(views / len(group), 1),
            "engagement_rate": round(engage / views, 4) if views else None,
            "share_rate": round(sum(r["shares"] or 0 for r in group) / views, 4)
            if views else None,
            "save_rate": round(sum(r["saves"] or 0 for r in group) / views, 4)
            if views else None,
            "mean_watch_through": round(sum(watch) / len(watch), 1)
            if watch else None,
            "sufficient": len(group) >= MIN_SAMPLE}
    return out


def analyze_metrics(rows):
    """Aggregates + ranked insights + optional ranking weights.

    Correlation in the user's own manual numbers only — no causal or
    platform-algorithm claims. Groups under MIN_SAMPLE are reported as
    insufficient and get neutral weight 1.0."""
    by_platform = _aggregate(rows, lambda r: r["platform"] or "unknown")
    by_hook = _aggregate(rows, lambda r: r["hook_type"])
    by_duration = _aggregate(rows, lambda r: _duration_bucket(r["duration_s"]))
    insights, warnings = [], []
    if len(rows) < MIN_SAMPLE:
        warnings.append(f"only {len(rows)} row(s): under n={MIN_SAMPLE} — "
                        "treat every pattern as anecdote, not evidence")
    for dimension, groups in (("hook_type", by_hook),
                              ("duration", by_duration),
                              ("platform", by_platform)):
        ranked = sorted(((name, g) for name, g in groups.items()
                         if g["sufficient"] and g["engagement_rate"] is not None),
                        key=lambda kv: kv[1]["engagement_rate"], reverse=True)
        for name, g in ranked:
            insights.append({
                "dimension": dimension, "group": name, "n": g["n"],
                "engagement_rate": g["engagement_rate"],
                "mean_views": g["mean_views"],
                "note": "association in your imported numbers only; "
                        "not proof the factor caused the result"})
        small = [n for n, g in groups.items() if not g["sufficient"]]
        if small:
            warnings.append(f"{dimension}: insufficient sample (n<{MIN_SAMPLE}) "
                            f"for {', '.join(sorted(small))} — no ranking used")

    def weights(groups):
        rates = [g["engagement_rate"] for g in groups.values()
                 if g["sufficient"] and g["engagement_rate"]]
        mean = sum(rates) / len(rates) if rates else 0
        out = {}
        for name, g in groups.items():
            if g["sufficient"] and mean and g["engagement_rate"]:
                out[name] = round(min(1.2, max(0.8,
                                               g["engagement_rate"] / mean)), 3)
            else:
                out[name] = 1.0
        return out

    return {"rows": len(rows), "by_platform": by_platform,
            "by_hook_type": by_hook, "by_duration_bucket": by_duration,
            "insights": insights, "warnings": warnings,
            "weights": {"hook_type": weights(by_hook),
                        "duration_bucket": weights(by_duration)},
            "min_sample": MIN_SAMPLE,
            "note": "local learning from manually imported metrics; weights "
                    "clamped 0.8-1.2, neutral 1.0 under n=10; no causal claims"}


def apply_weights(clips, weights):
    """Optionally re-score candidate clips with learned weights. Returns
    copies with weighted_score; originals untouched, opt-in only."""
    hook_w = (weights or {}).get("hook_type", {})
    dur_w = (weights or {}).get("duration_bucket", {})
    out = []
    for clip in clips:
        duration = None
        if clip.get("end") is not None and clip.get("start") is not None:
            duration = float(clip["end"]) - float(clip["start"])
        factor = hook_w.get(str(clip.get("hook_type", "unknown")).lower(), 1.0) \
            * dur_w.get(_duration_bucket(duration), 1.0)
        out.append({**clip, "weight_factor": round(factor, 3),
                    "weighted_score": round(float(clip.get("score", 0)) * factor, 3)})
    return sorted(out, key=lambda c: c["weighted_score"], reverse=True)


# --- Meta intelligence -----------------------------------------------------
def ad_readiness_check(*, duration_s=None, has_captions=True, hook_at_s=0.0,
                       has_cta=True, width=1080, height=1920,
                       caption_y=0.60, disclaimer=False):
    """Heuristic Meta ad-creative checklist. Not Meta policy, not approval."""
    items = []

    def item(name, status, detail):
        items.append({"check": name, "status": status, "detail": detail})

    item("hook_early", "pass" if hook_at_s <= 3 else "warn",
         f"hook at {hook_at_s}s (heuristic: inside first ~3s)")
    item("captions_burned_in", "pass" if has_captions else "fail",
         "burned captions present" if has_captions else
         "no captions — Facebook Reels ads do not auto-caption per Meta summary")
    bottom = 0.40 if disclaimer else 0.35
    item("safe_zone", "pass" if caption_y <= 1 - bottom else "warn",
         f"caption y={caption_y:.2f}; keep above {1 - bottom:.2f} "
         f"({'40% bottom with disclaimer' if disclaimer else '35% bottom'} "
         "per Meta Ads Guide summary)")
    item("cta_present", "pass" if has_cta else "warn",
         "CTA present" if has_cta else "no CTA in copy/creative plan")
    item("aspect_9_16", "pass" if height and abs(width / height - 9 / 16) <= 0.02
         else "warn", f"{width}x{height}; Reels ads are 9:16 "
                      "(1440x2560 recommended in ads guide summary)")
    item("primary_text_short", "info",
         "Meta summary: Reels primary text renders best <=44 chars; "
         "general guidance 125/40/25 for primary/headline/description")
    variants = ["9:16 1080x1920 (Reels/Stories)", "4:5 1080x1350 (Feed)",
                "1:1 1080x1080 (Feed)"]
    return {"items": items, "aspect_variants_to_prepare": variants,
            "ready": not any(i["status"] == "fail" for i in items),
            "note": "heuristic checklist from sourced Meta guidance summaries; "
                    "not a Meta policy guarantee or ad approval prediction",
            "source": _META_SRC}


def build_meta_pack(*, title, transcript="", topic="", keywords=(), cta="",
                    locale="", duration_s=None, width=1080, height=1920,
                    has_captions=True, hook_at_s=0.0, files=()):
    """IG vs FB variants + cross-post checklist + dry-run publish manifest.
    Manifest only — no API call, no publishing, approval gate closed."""
    pack = build_social_pack(title=title, transcript=transcript, topic=topic,
                             keywords=keywords, cta=cta, locale=locale,
                             platforms=["instagram_reels", "facebook_reels"],
                             duration_s=duration_s, width=width, height=height,
                             has_captions=has_captions)
    differences = [
        {"aspect": "safe_zone", "instagram": "14% top / 35% bottom / 6% sides",
         "facebook": "same Meta margins — one layout can serve both"},
        {"aspect": "captions", "instagram": "burn in; do not rely on auto-captions",
         "facebook": "burn in — FB Reels ads do not auto-caption per Meta summary"},
        {"aspect": "caption_copy", "instagram": "hook first line; link behaviour "
         "is profile/bio-centric (guidance, verify in app)",
         "facebook": "caption can carry more context; verify link rendering "
                     "in app before relying on it (guidance)"},
        {"aspect": "cover", "instagram": "cover shows on profile grid — centre "
         "the subject/text", "facebook": "cover matters less on feed; keep "
         "text in safe zone anyway"},
        {"aspect": "duration", "instagram": "long Reels exist; >180s reported "
         "not recommended to new audiences",
         "facebook": "reported no min/max since 2025-06 (secondary source)"},
    ]
    checklist = [
        "Export 9:16 master; check captions end above bottom safe line",
        "IG: set cover, hook-first caption, hashtags within cap",
        "FB: reuse master, expand caption context, confirm captions burned in",
        "Confirm media rights + human approval before any posting",
        "Post manually or via an approved tool — ClipOps does not publish",
        "After posting, record metrics CSV for the local learning loop",
    ]
    manifest = {
        "kind": "clipops_meta_publish_manifest", "dry_run": True,
        "publish": False, "api_calls": 0,
        "approval": {"required": True, "approved": False,
                     "rights_confirmed": False, "approver": None,
                     "note": "a human must flip approved + rights_confirmed "
                             "outside ClipOps; manifest alone never publishes"},
        "title": str(title)[:200], "files": [str(f) for f in files],
        "platforms": {k: {"caption_en": v["caption_en"],
                          "caption_ar": v["caption_ar"],
                          "hashtags": v["hashtags"]["combined"],
                          "cover_text": v["cover_text"]}
                      for k, v in pack["variants"].items()},
        "checklist": checklist}
    return {"variants": pack["variants"], "differences": differences,
            "cross_post_checklist": checklist, "manifest": manifest,
            "manifest_json": json.dumps(manifest, ensure_ascii=False, indent=2),
            "ad_readiness": ad_readiness_check(
                duration_s=duration_s, has_captions=has_captions,
                hook_at_s=hook_at_s, has_cta=bool(cta) or True,
                width=width, height=height),
            "posted": False,
            "note": "Meta pack is planning copy + dry-run manifest only; "
                    "no publishing, no API calls, no credentials"}


# --- looping ---------------------------------------------------------------
_STOP = {"the", "a", "an", "and", "or", "to", "of", "in", "is", "it",
         "في", "من", "و", "ما", "لا", "على", "أن", "ان"}


def _content_words(text):
    return {w.lower() for w in _WORD.findall(str(text))
            if len(w) > 2 and w.lower() not in _STOP}


def loop_score(cues=None, *, text="", duration_s=None,
               energy_start=None, energy_end=None):
    """Heuristic loopability: opening/closing similarity, callback ending,
    sentence completeness, optional audio-energy similarity. 0-1 score
    with components; editorial guidance only."""
    if cues:
        ordered = sorted(cues, key=lambda c: float(c["start"]))
        full = " ".join(str(c["text"]) for c in ordered)
        duration_s = duration_s or (float(ordered[-1]["end"])
                                    - float(ordered[0]["start"]))
        opening = str(ordered[0]["text"])
        closing = str(ordered[-1]["text"])
    else:
        full = str(text)
        sentences = [s.strip() for s in
                     re.split(r"(?<=[.!?؟])\s+", full.strip()) if s.strip()]
        opening = sentences[0] if sentences else ""
        closing = sentences[-1] if sentences else ""
    open_words, close_words = _content_words(opening), _content_words(closing)
    union = open_words | close_words
    lexical = len(open_words & close_words) / len(union) if union else 0.0
    callback = bool(open_words & close_words) or closing.rstrip().endswith(("?", "؟"))
    ends_clean = full.rstrip().endswith((".", "!", "?", "؟", "…"))
    starts_clean = bool(opening) and opening[0].isalnum()
    energy = None
    if energy_start is not None and energy_end is not None:
        a, b = float(energy_start), float(energy_end)
        energy = round(1 - min(1.0, abs(a - b) / max(a, b, 1e-9)), 3)
    components = {"lexical_similarity": round(lexical, 3),
                  "callback_ending": callback,
                  "ends_on_sentence": ends_clean,
                  "starts_clean": starts_clean,
                  "energy_similarity": energy}
    score = 0.45 * lexical + 0.2 * callback + 0.2 * ends_clean \
        + 0.15 * (energy if energy is not None else (1.0 if starts_clean else 0))
    suggestions = []
    if lexical < 0.15:
        suggestions.append("end on a callback to the opening line/keyword "
                           "so the restart feels continuous")
    if not ends_clean:
        suggestions.append("trim/extend to a sentence end before looping")
    if closing.rstrip().endswith(("?", "؟")):
        suggestions.append("question ending can loop into the opening answer — "
                           "check the seam by ear")
    if duration_s and duration_s > 60:
        suggestions.append("long clip: loop seam matters less; consider a "
                           "shorter loop cut")
    return {"loop_score": round(min(1.0, score), 3), "components": components,
            "opening": opening[:160], "closing": closing[:160],
            "duration_s": duration_s, "suggestions": suggestions,
            "note": "heuristic loopability for editorial review; not a "
                    "watch-time or retention prediction"}


def find_loop_point(cues, *, min_seconds=8, max_seconds=90):
    """Pick the cue boundary whose closing line best echoes the opening."""
    ordered = sorted(cues, key=lambda c: float(c["start"]))
    if len(ordered) < 2:
        raise ValueError("loop-point finder needs at least 2 cues")
    start = float(ordered[0]["start"])
    best = None
    for i in range(1, len(ordered)):
        end = float(ordered[i]["end"])
        length = end - start
        if length < min_seconds:
            continue
        if length > max_seconds:
            break
        scored = loop_score(ordered[:i + 1])
        if best is None or scored["loop_score"] > best["loop_score"]:
            best = {"start": round(start, 3), "end": round(end, 3),
                    "duration_s": round(length, 3), **scored}
    if best is None:
        raise ValueError("no cue boundary inside the loop duration guardrails")
    return best


def loop_render_command(source, output, *, duration_s, crossfade_s=0.5,
                        ffmpeg="ffmpeg"):
    """FFmpeg args for a seamless tail->head crossfade loop render.
    Output duration = duration_s - crossfade_s; final frames blend into
    the opening so playback restart is continuous. Plan or run via
    render_loop(); guardrails enforced here."""
    duration_s, crossfade_s = float(duration_s), float(crossfade_s)
    if not math.isfinite(duration_s) or duration_s < 3:
        raise ValueError("loop render needs a clip of at least 3 seconds")
    if not 0.2 <= crossfade_s <= min(2.0, duration_s / 4):
        raise ValueError("crossfade must be 0.2s to min(2s, duration/4)")
    main = duration_s - crossfade_s
    offset = duration_s - 2 * crossfade_s
    filt = (
        f"[0:v]split=2[v1][v2];"
        f"[v1]trim=end={main:.3f},setpts=PTS-STARTPTS,fps=30,format=yuv420p[vm];"
        f"[v2]trim=end={crossfade_s:.3f},setpts=PTS-STARTPTS,fps=30,"
        f"format=yuv420p[vh];"
        f"[vm][vh]xfade=transition=fade:duration={crossfade_s:.3f}"
        f":offset={offset:.3f}[vout];"
        f"[0:a]asplit=2[a1][a2];"
        f"[a1]atrim=end={main:.3f},asetpts=PTS-STARTPTS[am];"
        f"[a2]atrim=end={crossfade_s:.3f},asetpts=PTS-STARTPTS[ah];"
        f"[am][ah]acrossfade=d={crossfade_s:.3f}[aout]")
    return [ffmpeg, "-v", "error", "-nostdin", *MEDIA_INPUT_OPTIONS,
            "-i", str(source), "-filter_complex", filt,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-y", str(output)]


def render_loop(source, output, *, duration_s, crossfade_s=0.5,
                runner=subprocess.run):
    """Run the loop render locally. Returns a report; raises on failure
    with ffmpeg's last error line only."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("ffmpeg not found; install ffmpeg, then retry")
    if not Path(source).is_file():
        raise ValueError("loop render source file not found")
    if Path(source).resolve() == Path(output).resolve():
        raise ValueError("loop output must differ from the source file")
    cmd = loop_render_command(source, output, duration_s=duration_s,
                              crossfade_s=crossfade_s, ffmpeg=ffmpeg)
    started = time.perf_counter()
    proc = runner(cmd, capture_output=True, text=True, timeout=1800,
                  stdin=subprocess.DEVNULL)
    if proc.returncode != 0 or not Path(output).is_file():
        tail = (proc.stderr or "").strip().splitlines()
        raise ValueError("loop render failed: "
                         + (tail[-1][:200] if tail else "no ffmpeg output"))
    return {"output": str(output), "bytes": Path(output).stat().st_size,
            "output_duration_s": round(float(duration_s) - crossfade_s, 3),
            "crossfade_s": crossfade_s,
            "seconds": round(time.perf_counter() - started, 3),
            "note": "local render only; original file untouched"}


PUBLISHING_DESTINATIONS = {
    "tiktok": {
        "label": "TikTok",
        "url": "https://www.tiktok.com/upload?lang=en",
        "max_chars": 2200,
        "max_duration_s": 600,
        "recommended_aspect": "9:16",
        "source_note": "Conservative 2200-char caption cap; duration varies by account.",
    },
    "instagram": {
        "label": "Instagram",
        "url": "https://www.instagram.com/",
        "max_chars": 2200,
        "max_duration_s": 1200,
        "recommended_aspect": "9:16",
        "source_note": "Reels guidance: 9:16 organic, keep text inside top 14% / bottom 35% safe box.",
    },
    "facebook": {
        "label": "Facebook",
        "url": "https://business.facebook.com/latest/composer",
        "max_chars": 2200,
        "max_duration_s": None,
        "recommended_aspect": "9:16",
        "source_note": "Burn captions in; Meta Reels ads do not auto-caption.",
    },
    "youtube": {
        "label": "YouTube",
        "url": "https://studio.youtube.com/",
        "max_chars": 100,
        "max_duration_s": 180,
        "recommended_aspect": "9:16",
        "source_note": "Shorts rule: square/vertical <=180s; 100-char title budget.",
    },
    "threads": {
        "label": "Threads",
        "url": "https://www.threads.net/",
        "max_chars": 500,
        "max_duration_s": 300,
        "recommended_aspect": "9:16",
        "source_note": "500-char post limit; manual review recommended.",
    },
    "linkedin": {
        "label": "LinkedIn",
        "url": "https://www.linkedin.com/feed/",
        "max_chars": 3000,
        "max_duration_s": 600,
        "recommended_aspect": "4:5",
        "source_note": "3000-char post limit; vertical/4:5 video readable in feed.",
    },
    "x": {
        "label": "X",
        "url": "https://x.com/compose/post",
        "max_chars": 280,
        "max_duration_s": 140,
        "recommended_aspect": "16:9",
        "source_note": "Standard 280-char post limit and 140s video baseline (account tiers vary).",
    },
    "bluesky": {
        "label": "Bluesky",
        "url": "https://bsky.app/",
        "max_chars": 300,
        "max_duration_s": 180,
        "recommended_aspect": "9:16",
        "source_note": "300-grapheme post limit; manual video upload verification.",
    },
}


def evaluate_publish_readiness(platform, *, caption="", duration_s=None, dimensions=None):
    """Evaluate manual handoff readiness for any supported destination.

    Never posts, never authenticates, and never implies live verification.
    """
    key = str(platform or "").strip().lower()
    spec = PUBLISHING_DESTINATIONS.get(key)
    if spec is None:
        raise ValueError(
            f"unknown destination {platform!r}; choose from {sorted(PUBLISHING_DESTINATIONS)}"
        )
    text = str(caption or "")
    char_count = len(text)
    max_chars = spec["max_chars"]
    warnings = []
    if char_count > max_chars:
        warnings.append({
            "code": "caption_too_long",
            "severity": "error",
            "message": f"Caption is {char_count} chars (over {spec['label']} limit of {max_chars}).",
        })
    max_dur = spec["max_duration_s"]
    if duration_s is not None:
        dur = float(duration_s)
        if not math.isfinite(dur) or dur <= 0:
            warnings.append({
                "code": "invalid_duration",
                "severity": "error",
                "message": "Clip duration must be a positive number of seconds.",
            })
        elif max_dur is not None and dur > max_dur:
            warnings.append({
                "code": "duration_too_long",
                "severity": "warning",
                "message": f"{dur:.1f}s exceeds typical {spec['label']} limit ({max_dur}s).",
            })
    if dimensions and len(dimensions) == 2 and all(isinstance(v, (int, float)) and v > 0 for v in dimensions):
        w, h = dimensions
        ratio = w / h
        if spec["recommended_aspect"] == "9:16" and abs(ratio - 9 / 16) > 0.08:
            warnings.append({
                "code": "aspect_mismatch",
                "severity": "info",
                "message": f"{int(w)}x{int(h)} differs from {spec['label']} recommended 9:16.",
            })
    return {
        "platform": key,
        "label": spec["label"],
        "ok": not any(w["severity"] == "error" for w in warnings),
        "char_count": char_count,
        "max_chars": max_chars,
        "recommended_aspect": spec["recommended_aspect"],
        "warnings": warnings,
        "source_note": spec["source_note"],
        "posted": False,
        "auto_publish": False,
        "note": "Manual handoff readiness only; ClipOps never posts or verifies live uploads.",
    }
