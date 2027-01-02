"""Local-first daily social platform intelligence for ClipOps.

Imports official platform or Metricool CSV/JSON exports, optionally checks
public YouTube channel RSS feeds, and writes a private read-only report.
No scraping, credentials, paid APIs, scheduling, or publishing.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
import re
import statistics
import tempfile
from typing import Any
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

MAX_FILES = 50
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ROWS = 50_000
MAX_CHANNELS = 20
MAX_FEED_BYTES = 1_000_000
PLATFORMS = {"tiktok", "youtube", "instagram", "facebook", "bluesky", "x", "linkedin"}
PREFIXES = {
    "TKPO": "tiktok", "YTVV": "youtube", "YTVP": "youtube",
    "BKPO": "bluesky", "IG": "instagram", "FB": "facebook",
    "TW": "x", "LI": "linkedin",
}


def _tz():
    return datetime.now().astimezone().tzinfo or timezone.utc


def _dt(value: Any, tz=None) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        result = value
    else:
        raw = str(value).strip()
        try:
            result = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            result = None
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
                try:
                    result = datetime.strptime(raw, fmt)
                    break
                except ValueError:
                    pass
            if result is None:
                return None
    zone = tz or _tz()
    if result.tzinfo is None:
        result = result.replace(tzinfo=zone)
    return result.astimezone(zone)


def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _pick(row: dict[str, Any], *names: str) -> Any:
    mapping = {_key(k): v for k, v in row.items()}
    for name in names:
        value = mapping.get(_key(name))
        if value not in (None, ""):
            return value
    return None


def _num(value: Any) -> float | None:
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        raw = str(value).strip().replace(",", "").replace("$", "")
        if raw.endswith("%"):
            raw = raw[:-1]
        result = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and result >= 0 else None


def _ratio(value: float | None) -> float | None:
    return value / 100 if value is not None and value > 1 else value


def _duration(value: Any) -> float | None:
    direct = _num(value)
    if direct is not None:
        return direct
    parts = str(value or "").split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        numbers = [float(part) for part in parts]
        if not all(math.isfinite(n) and n >= 0 for n in numbers):
            return None
        return numbers[0] * 60 + numbers[1] if len(numbers) == 2 else numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
    except ValueError:
        return None


def _safe_public_url(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 2048:
        return ""
    try:
        parsed = urlsplit(value.strip())
    except ValueError:
        return ""
    if parsed.scheme.lower() != "https" or not parsed.netloc or parsed.username or parsed.password:
        return ""
    if any(ord(ch) < 32 for ch in value):
        return ""
    return value.strip()


def _platform(row: dict[str, Any], filename: str) -> str | None:
    named = _pick(row, "platform", "network", "social_network", "socialNetwork")
    if named:
        value = str(named).strip().lower().replace("twitter", "x")
        return value if value in PLATFORMS else None
    for name in row:
        upper = str(name).upper()
        for prefix, value in PREFIXES.items():
            if upper.startswith(prefix):
                return value
    stem = filename.lower()
    return next((p for p in PLATFORMS if p in stem), None)


def _rows_from_json(path: Path, data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if not isinstance(data, dict):
        raise ValueError("JSON export must contain objects or a list of objects")
    for name in ("posts", "videos", "data", "items"):
        value = data.get(name)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
    rows, headers = data.get("rows"), data.get("headers")
    if isinstance(rows, list):
        columns = []
        if isinstance(headers, list) and headers:
            head = headers[0]
            if isinstance(head, dict):
                columns = head.get("columns", [])
            elif isinstance(head, list):
                columns = head
        result = []
        for item in rows:
            if isinstance(item, dict):
                result.append(item)
            elif isinstance(item, list) and columns:
                result.append(dict(zip(columns, item)))
        return result
    if any(k in data for k in ("platform", "views", "view_count", "post_url")):
        return [data]
    raise ValueError("JSON file does not contain recognizable post rows")


def _load(path: Path) -> list[dict[str, Any]]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Input must be a regular local file")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Input exceeds the 10 MB per-file limit")
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            return [dict(row) for row in csv.DictReader(stream)]
    if path.suffix.lower() == ".json":
        return _rows_from_json(path, json.loads(path.read_text(encoding="utf-8-sig")))
    return []


def normalize_row(row: dict[str, Any], filename: str, tz=None) -> dict[str, Any] | None:
    platform = _platform(row, filename)
    if not platform:
        return None
    zone = tz or _tz()
    published = _dt(_pick(
        row, "published_at", "publish_date", "published", "created_at",
        "date_published", "date", "TKPO02", "YTVV02", "YTVP02", "BKPO02"), zone)
    if published is None:
        return None
    views = _num(_pick(row, "views", "view_count", "video_views", "TKPO07", "YTVV06", "YTVP06"))
    # Text-first networks may not expose view counts; preserve engagement-only posts.
    account = str(_pick(row, "account", "handle", "username", "channel", "brand") or "default").strip()
    url = _safe_public_url(_pick(row, "post_url", "video_url", "url", "shareurl", "TKPO03", "YTVV05", "YTVP05", "BKPO06"))
    post_id = str(_pick(row, "post_id", "video_id", "id", "TKPO04", "YTVV04", "YTVP04") or "")
    caption = str(_pick(row, "caption", "description", "text", "title", "TKPO05", "YTVV17", "YTVP17", "BKPO03") or "").strip()
    identity = post_id or url or (published.isoformat() + "|" + caption[:120])
    key = hashlib.sha256(f"{platform}|{account}|{identity}".encode("utf-8")).hexdigest()[:24]
    likes = _num(_pick(row, "likes", "like_count", "TKPO08", "YTVV09", "YTVP09", "BKPO08"))
    comments = _num(_pick(row, "comments", "comment_count", "replies", "TKPO09", "YTVV11", "YTVP11", "BKPO09"))
    shares = _num(_pick(row, "shares", "share_count", "reposts", "TKPO10", "YTVV12", "YTVP12", "BKPO10"))
    saves = _num(_pick(row, "saves", "save_count", "bookmarks", "TKPO23"))
    followers = _num(_pick(row, "followers", "follower_count", "subscribers"))
    duration = _duration(_pick(row, "duration_seconds", "duration", "video_duration", "TKPO06"))
    average_watch = _duration(_pick(row, "average_watch_seconds", "average_view_duration", "avg_watch_time", "TKPO15", "YTVV08", "YTVP08"))
    completion = _ratio(_num(_pick(row, "completion_rate", "full_video_watched_rate", "TKPO13")))
    interactions = [v for v in (likes, comments, shares, saves) if v is not None]
    total = sum(interactions) if interactions else None
    snapshot = _dt(_pick(row, "snapshot_at", "collected_at", "as_of", "exported_at"), zone)
    return {
        "key": key, "platform": platform, "account": account,
        "post_id": post_id, "post_url": url, "caption": caption[:2000],
        "format": str(_pick(row, "format", "post_type", "type", "TKPO22", "BKPO07") or "unspecified"),
        "published_at": published.isoformat(),
        "snapshot_at": snapshot.isoformat() if snapshot else None,
        "views": views, "likes": likes, "comments": comments,
        "shares": shares, "saves": saves, "followers": followers,
        "duration_seconds": duration, "average_watch_seconds": average_watch,
        "completion_rate": completion, "total_interactions": total,
        "engagement_rate": total / views if total is not None and views is not None and views > 0 else None,
        "share_rate": shares / views if shares is not None and views is not None and views > 0 else None,
        "save_rate": saves / views if saves is not None and views is not None and views > 0 else None,
        "watch_ratio": average_watch / duration if average_watch is not None and duration and duration > 0 else None,
        "source_file": Path(filename).name,
    }


def _median(values: list[float]) -> float | None:
    clean = [v for v in values if math.isfinite(v)]
    return statistics.median(clean) if clean else None


def build_report(rows: list[dict[str, Any]], feeds: list[dict[str, str]], generated_at: datetime,
                 source_files: list[dict[str, Any]], warnings: list[str]) -> dict[str, Any]:
    snapshots: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        snapshots[row["key"]].append(row)
    latest = []
    deltas = []
    for key, items in snapshots.items():
        items.sort(key=lambda x: x.get("snapshot_at") or x["published_at"])
        latest.append(items[-1])
        if len(items) > 1:
            prev, curr = items[-2], items[-1]
            if prev.get("snapshot_at") and curr.get("snapshot_at"):
                previous_time = _dt(prev["snapshot_at"], generated_at.tzinfo)
                current_time = _dt(curr["snapshot_at"], generated_at.tzinfo)
                hours = (current_time - previous_time).total_seconds() / 3600
                if hours > 0:
                    views_delta = (
                        max(0, curr["views"] - prev["views"])
                        if curr["views"] is not None and prev["views"] is not None
                        else None
                    )
                    deltas.append({
                        "platform": curr["platform"], "account": curr["account"],
                        "post_url": curr["post_url"],
                        "views_delta": views_delta,
                        "interval_hours": round(hours, 2),
                    })
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in latest:
        groups[(row["platform"], row["account"])].append(row)
    summaries, recommendations = [], []
    for (platform, account), posts in sorted(groups.items()):
        views = [p["views"] for p in posts if p["views"] is not None]
        engagements = [p["engagement_rate"] for p in posts if p["engagement_rate"] is not None]
        share_rates = [p["share_rate"] for p in posts if p["share_rate"] is not None]
        save_rates = [p["save_rate"] for p in posts if p["save_rate"] is not None]
        ordered = sorted(posts, key=lambda x: x["views"] if x["views"] is not None else -1, reverse=True)
        summary = {
            "platform": platform, "account": account, "post_count": len(posts),
            "total_views": round(sum(views), 2) if views else None,
            "median_views": round(_median(views), 2) if views else None,
            "median_engagement_rate": _median(engagements),
            "median_share_rate": _median(share_rates),
            "median_save_rate": _median(save_rates),
            "median_completion_rate": _median(
                [p["completion_rate"] for p in posts if p["completion_rate"] is not None]
            ),
            "median_watch_ratio": _median(
                [p["watch_ratio"] for p in posts if p["watch_ratio"] is not None]
            ),
            "sample_quality": "directional" if len(posts) >= 5 else "small_sample",
            "top_posts": [{
                "views": p["views"], "caption": p["caption"][:160],
                "engagement_rate": p["engagement_rate"], "share_rate": p["share_rate"],
                "url": p["post_url"], "published_at": p["published_at"],
            } for p in ordered[:5]],
        }
        summaries.append(summary)
        if len(posts) >= 5:
            median_share = _median(share_rates)
            share_leader = max((p for p in posts if p["share_rate"] is not None),
                               key=lambda x: x["share_rate"], default=None)
            if share_leader and median_share is not None and share_leader["share_rate"] >= max(0.0001, median_share * 1.5):
                recommendations.append({
                    "platform": platform, "account": account,
                    "signal": "share-rate-outlier",
                    "evidence": {"post_share_rate": share_leader["share_rate"],
                                 "account_median_share_rate": median_share, "sample_posts": len(posts)},
                    "test": "Review the opening and payoff, then make one new clip using the same structural pattern with fresh wording.",
                    "source_url": share_leader["post_url"],
                })
            # Completion rate and average-watch ratio are not interchangeable.
            # Each baseline is computed only from posts carrying that exact measure.
            for metric, signal, label in (
                ("completion_rate", "completion-rate-outlier", "completion rate"),
                ("watch_ratio", "average-watch-ratio-outlier", "average watch ratio"),
            ):
                comparable = [p for p in posts if p[metric] is not None]
                if len(comparable) < 5:
                    continue
                baseline = _median([p[metric] for p in comparable])
                leader = max(comparable, key=lambda p: p[metric])
                value = leader[metric]
                if baseline is not None and value >= max(0.01, baseline * 1.25):
                    recommendations.append({
                        "platform": platform, "account": account,
                        "signal": signal,
                        "evidence": {
                            "metric": label,
                            "best_value": value,
                            "account_median": baseline,
                            "comparable_posts": len(comparable),
                        },
                        "test": "Inspect the first three seconds and visual change rhythm; use that pacing in one new cut and compare.",
                        "source_url": leader["post_url"],
                    })
        else:
            recommendations.append({
                "platform": platform, "account": account, "signal": "insufficient-sample",
                "evidence": {"sample_posts": len(posts), "minimum_for_directional_tests": 5},
                "test": "Collect at least five comparable posts before inferring a repeatable creative pattern.",
                "source_url": "",
            })
    return {
        "schema_version": 1, "generated_at": generated_at.isoformat(),
        "posts": len(latest), "snapshots": len(rows),
        "platform_summaries": summaries, "snapshot_deltas": deltas,
        "youtube_new_uploads": feeds, "recommendations": recommendations,
        "source_files": source_files, "warnings": warnings,
        "interpretation_rules": [
            "Compare performance only within the same platform and account; do not make a cross-platform winner score.",
            "Missing saves, shares or retention values mean not reported, not zero.",
            "Completion rate and average watch ratio are separate metrics; their baselines and outlier tests are never mixed.",
            "Small samples are descriptive, not statistically conclusive.",
            "Public YouTube RSS provides new upload titles and dates only, not views or retention.",
        ],
        "published_or_scheduled_posts": 0, "external_posting": False,
    }


def _safe_dir(parent: Path, name: str) -> Path:
    path = parent / name
    if path.is_symlink():
        raise ValueError(f"{name} cannot be a symbolic link")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(parent.resolve(strict=True)):
        raise ValueError(f"{name} must remain inside the private intelligence folder")
    return resolved


def _atomic_write(path: Path, content: str) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         prefix=f".{path.name}.", suffix=".tmp",
                                         dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _watchlist(base: Path) -> list[dict[str, str]]:
    path = base / "watchlist.json"
    if path.is_symlink() or not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    channels = data.get("youtube_channels", []) if isinstance(data, dict) else []
    if not isinstance(channels, list):
        raise ValueError("watchlist.youtube_channels must be a list")
    clean = []
    for channel in channels[:MAX_CHANNELS]:
        if not isinstance(channel, dict):
            continue
        channel_id = str(channel.get("channel_id", "")).strip()
        if re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel_id):
            clean.append({"channel_id": channel_id, "name": str(channel.get("name") or channel_id)[:100]})
    return clean


def _fetch_feed(channel: dict[str, str]) -> list[dict[str, str]]:
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + channel["channel_id"]
    request = urllib.request.Request(url, headers={"User-Agent": "ClipOps-Social-Intel/1.0"})
    with urllib.request.urlopen(request, timeout=8) as response:
        data = response.read(MAX_FEED_BYTES + 1)
    if len(data) > MAX_FEED_BYTES:
        raise ValueError("YouTube RSS feed exceeds 1 MB")
    root = ET.fromstring(data)
    ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    result = []
    for entry in root.findall("atom:entry", ns)[:50]:
        video_id = entry.findtext("yt:videoId", "", ns)
        if not video_id:
            continue
        result.append({
            "channel": channel["name"],
            "title": entry.findtext("atom:title", "", ns)[:240],
            "published_at": entry.findtext("atom:published", "", ns),
            "url": "https://www.youtube.com/watch?v=" + video_id,
        })
    return result


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ClipOps Daily Social Intelligence",
        "",
        "Generated: " + report["generated_at"],
        f"Imported posts: {report['posts']} | snapshots: {report['snapshots']} | new YouTube uploads: {len(report['youtube_new_uploads'])}",
        "",
        "## Account performance",
    ]
    if not report["platform_summaries"]:
        lines.append("No post-level analytics rows were imported. Add official platform or Metricool CSV/JSON exports to the private inbox folder.")
    for summary in report["platform_summaries"]:
        lines.extend([
            "",
            f"### {summary['platform']} | {summary['account']}",
            (f"- Posts: {summary['post_count']}; total views in imported sample: {summary['total_views']:,.0f}" if summary["total_views"] is not None else f"- Posts: {summary['post_count']}; views unavailable in this platform/export"),
            f"- Median views/post: {summary['median_views']}",
            f"- Median engagement: {summary['median_engagement_rate']}",
            f"- Median share rate: {summary['median_share_rate']}",
            f"- Median save rate: {summary['median_save_rate']}",
            f"- Median completion rate: {summary['median_completion_rate']}",
            f"- Median average-watch ratio: {summary['median_watch_ratio']}",
            f"- Sample quality: {summary['sample_quality']}",
        ])
        for index, post in enumerate(summary["top_posts"], 1):
            views_label = (
                f"{post['views']:,.0f} views"
                if post["views"] is not None else "views unavailable"
            )
            lines.append(f"{index}. {post['caption'][:120]} | {views_label} | {post['url']}")
    lines.extend(["", "## Evidence-based clipping tests"])
    for item in report["recommendations"]:
        lines.extend([
            "",
            f"- **{item['platform']} / {item['account']} / {item['signal']}**",
            "  Evidence: " + json.dumps(item["evidence"], sort_keys=True),
            "  Test: " + item["test"],
            "  Source: " + (item["source_url"] or "not available"),
        ])
    lines.extend(["", "## New public YouTube uploads"])
    if not report["youtube_new_uploads"]:
        lines.append("No watchlist uploads found or no YouTube watchlist is configured.")
    for item in report["youtube_new_uploads"]:
        lines.append(f"- {item['channel']}: {item['title']} | {item['published_at']} | {item['url']}")
    lines.extend(["", "## Warnings and interpretation"])
    lines.extend("- " + warning for warning in report["warnings"])
    lines.extend("- " + rule for rule in report["interpretation_rules"])
    lines.extend(["", "No posts were scheduled or published."])
    return "\n".join(lines) + "\n"


def render_html(report: dict[str, Any]) -> str:
    sections = []
    for summary in report["platform_summaries"]:
        post_items = []
        for post in summary["top_posts"]:
            title = html.escape(post["caption"][:140] or "(caption unavailable)")
            link = ""
            if post["url"]:
                link = '<a href="' + html.escape(post["url"], quote=True) + '" rel="noreferrer">Open post</a>'
            post_items.append("<li><strong>" + html.escape(f"{post['views']:,.0f}" if post["views"] is not None else "views unavailable") +
                              " views</strong> | " + title + " " + link + "</li>")
        section = (
            '<section class="card"><h2>' + html.escape(summary["platform"]) + " | " +
            html.escape(summary["account"]) + "</h2><p>" +
            str(summary["post_count"]) + " posts | " +
            (html.escape(f"{summary['total_views']:,.0f}") if summary["total_views"] is not None else "views unavailable in this export") + "</p><p>Median views: " +
            html.escape(str(summary["median_views"])) + " | Engagement: " +
            html.escape(str(summary["median_engagement_rate"])) + " | Share rate: " +
            html.escape(str(summary["median_share_rate"])) + " | Saves: " +
            html.escape(str(summary["median_save_rate"])) + "</p><p>Completion rate: " +
            html.escape(str(summary["median_completion_rate"])) + " | Average watch ratio: " +
            html.escape(str(summary["median_watch_ratio"])) + "</p><p class=\"muted\">Sample: " +
            html.escape(summary["sample_quality"]) + "</p><ol>" +
            "".join(post_items) + "</ol></section>"
        )
        sections.append(section)
    recommendations = []
    for item in report["recommendations"]:
        recommendations.append(
            '<section class="card"><h3>' + html.escape(item["platform"]) + " | " +
            html.escape(item["signal"]) + "</h3><p>" + html.escape(item["test"]) +
            "</p><pre>" + html.escape(json.dumps(item["evidence"], indent=2)) + "</pre></section>"
        )
    feeds = []
    for item in report["youtube_new_uploads"]:
        feeds.append('<li><a href="' + html.escape(item["url"], quote=True) +
                     '" rel="noreferrer">' + html.escape(item["title"]) + "</a> | " +
                     html.escape(item["channel"]) + " | " +
                     html.escape(item["published_at"]) + "</li>")
    if not sections:
        sections.append('<section class="card"><h2>No analytics imported yet</h2><p>Put official platform or Metricool CSV/JSON exports in the private inbox, then run this report.</p></section>')
    rules = "".join("<li>" + html.escape(rule) + "</li>" for rule in report["interpretation_rules"])
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">' +
        '<meta name="viewport" content="width=device-width,initial-scale=1">' +
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">' +
        '<title>ClipOps Daily Social Intelligence</title><style>' +
        ':root{color-scheme:dark;font:15px/1.55 system-ui,sans-serif;background:#10151c;color:#edf2f7}' +
        'body{max-width:1100px;margin:0 auto;padding:24px}h1{font-size:26px}.muted{color:#9aa9b9}' +
        '.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}' +
        '.card{background:#1b2430;border:1px solid #344354;border-radius:12px;padding:16px;min-width:0}' +
        'a{color:#a5d3ff;overflow-wrap:anywhere}ol,ul{padding-left:22px}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#b8c6d5}' +
        '</style></head><body><h1>ClipOps Daily Social Intelligence</h1><p class="muted">Generated ' +
        html.escape(report["generated_at"]) + " | " + str(report["posts"]) +
        " posts | " + str(report["snapshots"]) + " snapshots</p><div class=\"grid\">" +
        "".join(sections) + '</div><h2>Evidence-based clipping tests</h2><div class="grid">' +
        ("".join(recommendations) or '<p class="muted">No directional test supported by the current sample.</p>') +
        '</div><h2>New public YouTube uploads</h2><ul>' +
        ("".join(feeds) or "<li>No watchlist uploads found.</li>") +
        '</ul><h2>Interpretation rules</h2><ul>' + rules +
        '</ul><p class="muted">Read-only report. It never schedules or publishes content.</p></body></html>'
    )


def run_daily(root: str | Path, *, output_directory: str | Path | None = None,
              now: datetime | None = None, fetch_public_feeds: bool = True) -> dict[str, Any]:
    private_root = Path(root).expanduser()
    if private_root.is_symlink():
        raise ValueError("Social intelligence root cannot be a symbolic link")
    private_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if private_root.is_symlink() or not private_root.is_dir():
        raise ValueError("Social intelligence root must be a local non-symlink directory")
    private_root = private_root.resolve(strict=True)
    base = _safe_dir(private_root, ".clipops-social-intel")
    inbox = _safe_dir(base, "inbox")
    if output_directory is None:
        output = _safe_dir(base, "reports")
    else:
        output = Path(output_directory).expanduser()
        if output.is_symlink():
            raise ValueError("Report output directory cannot be a symlink")
        cursor = output
        while cursor != private_root and private_root in cursor.parents:
            if cursor.is_symlink():
                raise ValueError("Report output path contains a symbolic link")
            cursor = cursor.parent
        output.mkdir(mode=0o700, parents=True, exist_ok=True)
        output = output.resolve(strict=True)
        if not output.is_relative_to(private_root):
            raise ValueError("Report output must remain under the private ClipOps data root")

    current = now or datetime.now().astimezone()
    zone = current.tzinfo or _tz()
    current = current.astimezone(zone)
    files = sorted(p for p in inbox.iterdir() if p.suffix.lower() in {".csv", ".json"} and p.is_file() and not p.is_symlink())[:MAX_FILES]
    warnings, source_files, rows = [], [], []
    row_count = 0
    for path in files:
        size_bytes = path.stat().st_size
        if size_bytes > MAX_FILE_BYTES:
            warnings.append(path.name + ": input exceeds the 10 MB per-file limit")
            continue
        with path.open("rb") as source_stream:
            digest = hashlib.file_digest(source_stream, "sha256").hexdigest()
        source_files.append({"name": path.name, "sha256": digest, "bytes": size_bytes})
        try:
            loaded = _load(path)
            remaining = max(0, MAX_ROWS - row_count)
            if len(loaded) > remaining:
                warnings.append("Input row limit of 50,000 reached; remaining rows skipped.")
                loaded = loaded[:remaining]
            row_count += len(loaded)
            for item in loaded:
                normalized = normalize_row(item, path.name, zone)
                if normalized:
                    rows.append(normalized)
        except (OSError, ValueError, json.JSONDecodeError, csv.Error) as exc:
            warnings.append(path.name + ": " + str(exc)[:180])
    if len(list(inbox.iterdir())) > MAX_FILES:
        warnings.append("Only the first 50 sorted input files were processed.")

    unique = {}
    for row in rows:
        unique[(row["key"], row.get("snapshot_at") or "latest")] = row
    rows = list(unique.values())

    channels = _watchlist(base)
    feed_items, feed_requests = [], 0
    if fetch_public_feeds:
        for channel in channels:
            feed_requests += 1
            try:
                feed_items.extend(_fetch_feed(channel))
            except (OSError, ValueError, ET.ParseError, urllib.error.URLError) as exc:
                warnings.append("YouTube RSS " + channel["name"] + ": " + str(exc)[:140])
    cutoff = current - timedelta(days=7)
    feeds, seen = [], set()
    for item in feed_items:
        published = _dt(item["published_at"], zone)
        if published is None or published < cutoff or item["url"] in seen:
            continue
        seen.add(item["url"])
        feeds.append(item)
    feeds.sort(key=lambda x: x["published_at"], reverse=True)

    report = build_report(rows, feeds, current, source_files, warnings)
    date_key = current.strftime("%Y-%m-%d")
    state_file = base / "state.json"
    previous = {}
    if state_file.is_file() and not state_file.is_symlink():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            previous = state.get("input_hashes", {})
        except (OSError, ValueError):
            warnings.append("Previous state unreadable; input changes start from a new baseline.")
    current_hashes = {x["name"]: x["sha256"] for x in source_files}
    report["source_changes"] = {
        "changed_or_new": sorted(k for k, v in current_hashes.items() if previous.get(k) != v),
        "removed": sorted(set(previous) - set(current_hashes)),
    }
    report["input_files"] = len(source_files)
    report["input_rows_accepted"] = len(rows)
    report["public_feed_requests"] = feed_requests

    _atomic_write(output / ("social-intel-" + date_key + ".json"),
                  json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    _atomic_write(output / ("social-intel-" + date_key + ".md"), render_markdown(report))
    _atomic_write(output / "index.html", render_html(report))
    _atomic_write(state_file, json.dumps({
        "last_run_at": current.isoformat(),
        "last_run_date": date_key,
        "input_hashes": current_hashes,
        "input_rows": len(rows),
    }, indent=2) + "\n")
    return {
        "date": date_key, "post_count": report["posts"],
        "platform_count": len(report["platform_summaries"]),
        "new_youtube_uploads": len(feeds),
        "changed_input_files": len(report["source_changes"]["changed_or_new"]),
        "warnings": warnings, "report_directory": str(output),
        "index": str(output / "index.html"),
        "json": str(output / ("social-intel-" + date_key + ".json")),
        "markdown": str(output / ("social-intel-" + date_key + ".md")),
        "read_only": True, "external_posting": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the local ClipOps daily social intelligence report.")
    parser.add_argument("--root", required=True, type=Path, help="Private ClipOps data root; do not use the source checkout.")
    parser.add_argument("--no-fetch", action="store_true", help="Do not fetch configured public YouTube RSS feeds.")
    args = parser.parse_args()
    print(json.dumps(run_daily(args.root, fetch_public_feeds=not args.no_fetch), indent=2))
