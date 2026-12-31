"""Source-anchored beat plans and offline storyboard previews for ClipOps.

This module is deliberately review-only. It does not edit project timelines,
approve footage, render final video, or contact external services.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import subprocess
import shutil
from typing import Any

from clipops_cache import hash_file
from clipops_compat import serialised
from PIL import Image
import tempfile
import uuid

MAX_SEGMENTS = 150_000
MAX_BEATS = 120
MAX_CUTS = 12
_END_SENTENCE = re.compile(r'[.!?؟。…]["\'»”’)]*\s*\Z', re.UNICODE)
_TOKEN = re.compile(r'[^\W_]+', re.UNICODE)


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{label} must be a finite number")
    return result


def _stable_id(prefix: str, value: str) -> str:
    return f"{prefix}_{hashlib.sha256(value.encode('utf-8')).hexdigest()[:14]}"


def _cue_identity(start: float, end: float, text: str, supplied: Any) -> str:
    if isinstance(supplied, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", supplied):
        return supplied
    # Source times, rather than the edited timeline position, keep anchors stable
    # when a reviewer trims the candidate around an unchanged transcript cue.
    return _stable_id("cue", f"{start:.3f}|{end:.3f}|{text}")


def _word_anchor(row: dict[str, Any], cue_id: str, retained_ranges: list[tuple[float, float]]) -> tuple[str, str]:
    words = row.get("words")
    if not isinstance(words, list):
        return cue_id, "cue"
    cue_start, cue_end = row["start"], row["end"]
    for word in words:
        if not isinstance(word, dict):
            continue
        token = word.get("word", word.get("text"))
        if not isinstance(token, str) or not token.strip():
            continue
        try:
            start = _number(word.get("start"), "word start")
            end = _number(word.get("end"), "word end")
        except ValueError:
            continue
        if start < cue_start - 0.05 or end > cue_end + 0.05 or end <= start:
            continue
        # Anchor only to a word that survives the reviewed cut list in full.
        if not any(kept_start <= start and kept_end >= end
                   for kept_start, kept_end in retained_ranges):
            continue
        supplied = word.get("id", word.get("word_id"))
        if isinstance(supplied, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", supplied):
            return supplied, "word"
        return _stable_id("word", f"{start:.3f}|{end:.3f}|{token.strip()}"), "word"
    return cue_id, "cue"


def _merge_ranges(ranges: list[tuple[float, float]]) -> list[tuple[float, float]]:
    merged: list[list[float]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1] + 0.001:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def _normalise_cuts(value: Any, start: float, end: float) -> list[tuple[float, float]]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_CUTS:
        raise ValueError("Candidate remove_ranges must be a bounded list")
    rows = []
    for pair in value:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("Each removed range must contain source start and end")
        a, b = _number(pair[0], "cut start"), _number(pair[1], "cut end")
        if a < start or b > end or b <= a:
            raise ValueError("Removed ranges must be ordered inside the selected source interval")
        rows.append((a, b))
    rows.sort()
    cursor = start
    kept = []
    for cut_start, cut_end in rows:
        if not cursor <= cut_start < cut_end <= end:
            raise ValueError("Reviewed cuts must be disjoint and inside the selected source interval")
        if cut_start > cursor:
            kept.append((cursor, cut_start))
        cursor = cut_end
    if cursor < end:
        kept.append((cursor, end))
    if not kept or min(b - a for a, b in kept) < 0.25:
        raise ValueError("Reviewed cuts must leave at least 0.25 seconds in every retained interval")
    return rows


def _kept_ranges(start: float, end: float,
                 cuts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    kept = []
    cursor = start
    for cut_start, cut_end in cuts:
        if cut_start > cursor:
            kept.append((cursor, cut_start))
        cursor = max(cursor, cut_end)
    if cursor < end:
        kept.append((cursor, end))
    return kept


def _map_visible_ranges(start: float, end: float,
                        kept: list[tuple[float, float]]) -> list[dict[str, float]]:
    mapped = []
    timeline_offset = 0.0
    for kept_start, kept_end in kept:
        left, right = max(start, kept_start), min(end, kept_end)
        if right > left:
            mapped.append({
                "source_start": round(left, 3),
                "source_end": round(right, 3),
                "timeline_start": round(timeline_offset + left - kept_start, 3),
                "timeline_end": round(timeline_offset + right - kept_start, 3),
            })
        timeline_offset += kept_end - kept_start
    return mapped


def build_storyboard_plan(
    segments: list[dict[str, Any]],
    *,
    source_duration: float,
    clip: dict[str, Any] | None = None,
    source_name: str = "source",
    max_beat_seconds: float = 8.0,
    gap_split_seconds: float = 1.25,
    max_beats: int = 80,
) -> dict[str, Any]:
    """Build deterministic beat IDs from original transcript/source coordinates.

    Cues with verified word timings anchor to the first word ID. Otherwise the
    cue itself is the anchor; this function never invents word timings.
    """
    duration = _number(source_duration, "source duration")
    maximum = _number(max_beat_seconds, "maximum beat duration")
    gap_limit = _number(gap_split_seconds, "beat gap threshold")
    if duration <= 0:
        raise ValueError("Source duration must be positive")
    if not 1.0 <= maximum <= 30.0:
        raise ValueError("Maximum beat duration must be between 1 and 30 seconds")
    if not 0.2 <= gap_limit <= 10.0:
        raise ValueError("Beat gap threshold must be between 0.2 and 10 seconds")
    if type(max_beats) is not int or not 1 <= max_beats <= MAX_BEATS:
        raise ValueError(f"Maximum beat count must be between 1 and {MAX_BEATS}")
    if not isinstance(segments, list) or len(segments) > MAX_SEGMENTS:
        raise ValueError("Transcript is missing or exceeds the supported cue limit")

    if clip is None:
        clip_start, clip_end, clip_id = 0.0, duration, None
        cut_values = []
    else:
        if not isinstance(clip, dict):
            raise ValueError("Candidate selection must be an object")
        clip_start = _number(clip.get("start"), "candidate start")
        clip_end = _number(clip.get("end"), "candidate end")
        clip_id = clip.get("id") if isinstance(clip.get("id"), str) else None
        cut_values = clip.get("remove_ranges", [])
    if clip_start < 0 or clip_end <= clip_start or clip_end > duration + 0.005:
        raise ValueError("Candidate selection must be inside the source duration")
    clip_end = min(clip_end, duration)
    cuts = _normalise_cuts(cut_values, clip_start, clip_end)
    kept = _kept_ranges(clip_start, clip_end, cuts)

    rows = []
    seen = set()
    for item in segments:
        if not isinstance(item, dict):
            raise ValueError("Transcript cues must be objects")
        start, end = _number(item.get("start"), "cue start"), _number(item.get("end"), "cue end")
        text = " ".join(str(item.get("text", "")).split())
        if start < 0 or end <= start or end > duration + 0.05 or not text or len(text) > 4096:
            raise ValueError("Transcript cue has invalid timing or text")
        if end <= clip_start or start >= clip_end:
            continue
        # Fully removed cues carry no spoken content into the edited timeline.
        if any(a <= start and b >= end for a, b in cuts):
            continue
        cue_id = _cue_identity(start, end, text, item.get("id", item.get("cue_id")))
        if cue_id in seen:
            cue_id = _stable_id("cue", f"{cue_id}|{start:.3f}|{end:.3f}|{text}")
        seen.add(cue_id)
        visible_start, visible_end = max(start, clip_start), min(end, clip_end)
        anchor_id, anchor_type = _word_anchor(
            {"start": visible_start, "end": visible_end, "words": item.get("words")},
            cue_id, kept)
        rows.append({
            "id": cue_id, "start": visible_start,
            "end": visible_end, "source_start": visible_start,
            "source_end": visible_end,
            "transcript_source_start": start, "transcript_source_end": end,
            "text": text,
            "anchor_id": anchor_id, "anchor_type": anchor_type,
            "partial_cut": any(start < b and end > a for a, b in cuts),
            "partial_candidate_clip": start < clip_start or end > clip_end,
        })
    rows.sort(key=lambda row: (row["start"], row["end"], row["id"]))

    groups: list[list[dict[str, Any]]] = []
    for row in rows:
        if not groups:
            groups.append([row])
            continue
        current = groups[-1]
        previous = current[-1]
        current_start = current[0]["start"]
        gap = row["start"] - previous["end"]
        cut_between = any(a < row["start"] and b > previous["end"] for a, b in cuts)
        sentence_end = bool(_END_SENTENCE.search(previous["text"]))
        too_long = row["end"] - current_start > maximum
        if gap > gap_limit or cut_between or sentence_end or too_long:
            groups.append([row])
        else:
            current.append(row)
    if len(groups) > max_beats:
        raise ValueError(
            f"Storyboard contains {len(groups)} beats; narrow the candidate or raise the beat limit (maximum {max_beats})."
        )

    beats = []
    for group in groups:
        start = min(row["start"] for row in group)
        end = max(row["end"] for row in group)
        anchor_id = group[0]["anchor_id"]
        beat_id = _stable_id("beat", f"{anchor_id}|{start:.3f}|{end:.3f}")
        excerpt = " ".join(row["text"] for row in group)
        words = _TOKEN.findall(excerpt)
        visible = _map_visible_ranges(start, end, kept)
        if not visible:
            continue
        warnings = []
        if any(row["partial_cut"] for row in group):
            warnings.append("A removed interval intersects a transcript cue; listen and verify the exact words.")
        if any(row["partial_candidate_clip"] for row in group):
            warnings.append("The candidate boundary trims a transcript cue; verify the opening and ending words.")
        if end - start > maximum:
            warnings.append("A single transcript cue exceeds the preferred beat duration; split only at reviewed word boundaries.")
        if any(row["anchor_type"] == "cue" for row in group):
            warnings.append("No verified word-level anchor was available for the opening cue.")
        beats.append({
            "id": beat_id,
            "anchor_id": anchor_id,
            "anchor_type": group[0]["anchor_type"],
            "cue_ids": [row["id"] for row in group],
            "opening_words": " ".join(words[:7]),
            "text": excerpt,
            "source_start": round(start, 3),
            "source_end": round(end, 3),
            "source_ranges": [[row["source_start"], row["source_end"]]
                              for row in visible],
            "visible_ranges": visible,
            "timeline_start": visible[0]["timeline_start"],
            "timeline_end": visible[-1]["timeline_end"],
            "visual_direction": {
                "status": "draft_proposal",
                "motion_recipe": "opening_phrase_reveal",
                "still_preview": None,
                "what_moves": (
                    f'Reveal the opening phrase “{" ".join(words[:7])}” with a restrained '
                    '250 ms emphasis; keep the source framing stable and avoid an unverified cutaway.'
                ),
                "caption_notes": "Preserve reviewed source wording, timing and Arabic right-to-left reading order.",
                "asset_notes": "No B-roll selected. Add only a local, rights-cleared asset after editor review.",
            },
            "warnings": warnings,
        })
    for index, beat in enumerate(beats):
        beat["transition_dependencies"] = [
            beats[j]["id"] for j in (index - 1, index + 1) if 0 <= j < len(beats)
        ]

    identity = {
        "source_name": Path(source_name).name,
        "source_duration": round(duration, 3),
        "candidate_id": clip_id,
        "candidate_range": [round(clip_start, 3), round(clip_end, 3)],
        "remove_ranges": [[round(a, 3), round(b, 3)] for a, b in cuts],
        "anchors": [beat["anchor_id"] for beat in beats],
    }
    plan_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
    return {
        "schema_version": 1,
        "plan_id": plan_id,
        "method": "source_time_transcript_anchors",
        "source": {"name": Path(source_name).name, "duration": round(duration, 3)},
        "candidate": {
            "id": clip_id, "start": round(clip_start, 3),
            "end": round(clip_end, 3),
            "remove_ranges": identity["remove_ranges"],
        },
        "timeline_duration": round(sum(b - a for a, b in kept), 3),
        "beats": beats,
        "human_approval_required": True,
        "edits_applied": False,
        "final_video_rendered": False,
        "network_calls": 0,
        "notes": [
            "Beat IDs are anchored to original transcript/source coordinates, not shortened timeline offsets.",
            "The storyboard is a proposal; it does not edit, approve, render or publish the project.",
            "Frame previews are sampled from the source. No generated or licensed B-roll is implied.",
        ],
    }


def beat_render_cache_key(source: str | Path, beat: dict[str, Any], settings: dict[str, Any] | None = None,
                          assets: list[str | Path] | None = None,
                          *, source_sha256: str | None = None) -> str:
    """Fingerprint one beat and its neighbors for dependency-aware render caches."""
    if not isinstance(beat, dict) or not isinstance(beat.get("id"), str) or not beat["id"]:
        raise ValueError("A beat with a stable ID is required")
    ranges = beat.get("source_ranges")
    if not isinstance(ranges, list) or not ranges:
        raise ValueError("Beat source ranges are required")
    normalized = []
    for pair in ranges:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("Beat source ranges must be source-second pairs")
        start, end = _number(pair[0], "beat source start"), _number(pair[1], "beat source end")
        if start < 0 or end <= start:
            raise ValueError("Beat source ranges must be positive and ordered")
        normalized.append([round(start, 3), round(end, 3)])
    dependencies = beat.get("transition_dependencies", [])
    if not isinstance(dependencies, list) or any(not isinstance(item, str) for item in dependencies):
        raise ValueError("Beat transition dependencies are invalid")
    payload = {
        "cache_schema": "clipops-beat-render-v1",
        "beat_id": beat["id"],
        "anchor_id": str(beat.get("anchor_id", "")),
        "transcript": str(beat.get("text", "")),
        "visual_direction": beat.get("visual_direction") or {},
        "source_ranges": normalized,
        "transition_dependencies": dependencies,
        "settings": settings or {},
    }
    source_digest = source_sha256 or hash_file(source)
    if not re.fullmatch(r"[0-9a-f]{64}", source_digest):
        raise ValueError("Source SHA-256 must be 64 lowercase hexadecimal characters")
    asset_digests = [hash_file(asset) for asset in (assets or [])]
    encoded = json.dumps({
        "files": [source_digest, *asset_digests],
        "settings": payload,
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _extract_frame(source: Path, timestamp: float, output: Path,
                   *, ffmpeg: str = "ffmpeg", timeout: int = 30) -> None:
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-ss", f"{timestamp:.3f}", "-i", str(source),
        "-frames:v", "1", "-vf",
        "scale=480:-2:force_original_aspect_ratio=decrease",
        "-q:v", "5", str(output),
    ]
    try:
        completed = subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=timeout, check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("FFmpeg is not available for storyboard frame previews") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Storyboard frame extraction timed out") from exc
    if completed.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg could not extract this beat's source frame")


def _atomic_write(path: Path, content: str) -> None:
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="",
            prefix=f".{path.name}.", suffix=".tmp",
            dir=path.parent, delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _valid_jpeg(path: Path) -> bool:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size < 4:
            return False
        with Image.open(path) as image:
            if image.format != "JPEG":
                return False
            image.verify()
        return True
    except (OSError, ValueError):
        return False


def _timestamp_for(beat: dict[str, Any]) -> float:
    ranges = beat.get("visible_ranges") or []
    if not ranges:
        return (float(beat["source_start"]) + float(beat["source_end"])) / 2
    selected = max(ranges, key=lambda row: row["source_end"] - row["source_start"])
    return (float(selected["source_start"]) + float(selected["source_end"])) / 2


def render_beat_previews(
    source: str | Path,
    plan: dict[str, Any],
    segments: list[dict[str, Any]],
    output_directory: str | Path,
    render_settings: dict[str, Any] | None = None,
    *,
    source_sha256: str | None = None,
    render_fn=None,
) -> dict[str, Any]:
    """Render independent cached beat preview MP4s through ClipOps' renderer.

    These are review previews, not final exports. The normal project render/QC/
    exact-output approval path remains authoritative. render_fn is injectable
    for hermetic tests; production lazily imports pilot_edit.render.
    """
    requested_source = Path(source).expanduser()
    if requested_source.is_symlink() or not requested_source.is_file():
        raise ValueError("Beat preview source must be a regular local media file")
    src = requested_source.resolve(strict=True)
    if not isinstance(plan, dict) or not isinstance(plan.get("beats"), list):
        raise ValueError("A valid storyboard plan is required")
    if not isinstance(segments, list) or len(segments) > MAX_SEGMENTS:
        raise ValueError("Beat preview transcript is missing or exceeds the cue limit")
    settings = dict(render_settings or {})
    if render_fn is None:
        from pilot_edit import render as render_fn

    out = Path(output_directory).expanduser()
    if out.is_symlink():
        raise ValueError("Beat preview output directory cannot be a symlink")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    out = out.resolve(strict=True)
    preview_root = out / "beat-previews"
    if preview_root.is_symlink():
        raise ValueError("Beat preview cache cannot be a symlink")
    preview_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    preview_root = preview_root.resolve(strict=True)
    if not preview_root.is_relative_to(out):
        raise ValueError("Beat preview cache must stay inside the storyboard folder")

    digest = source_sha256 or hash_file(src)
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Source SHA-256 must be 64 lowercase hexadecimal characters")
    completed = []
    cached = 0
    failures = 0

    for beat in plan["beats"]:
        if not isinstance(beat, dict) or not re.fullmatch(r"beat_[0-9a-f]{14}", str(beat.get("id", ""))):
            raise ValueError("Storyboard contains an invalid beat ID")
        beat_start = _number(beat.get("source_start"), "beat source start")
        beat_end = _number(beat.get("source_end"), "beat source end")
        beat_segments = []
        segment_fingerprint = []
        for cue in segments:
            if not isinstance(cue, dict):
                continue
            try:
                cue_start = _number(cue.get("start"), "cue start")
                cue_end = _number(cue.get("end"), "cue end")
            except ValueError:
                continue
            if cue_end <= beat_start or cue_start >= beat_end or cue_end <= cue_start:
                continue
            beat_segments.append(cue)
            normalized_cue = {
                "start": round(cue_start, 3),
                "end": round(cue_end, 3),
                "text": " ".join(str(cue.get("text") or "").split()),
                "speaker": str(cue.get("speaker") or ""),
                "speaker_id": str(cue.get("speaker_id") or ""),
            }
            words = cue.get("words")
            if isinstance(words, list):
                normalized_words = []
                for word in words:
                    if not isinstance(word, dict):
                        continue
                    try:
                        word_start = _number(word.get("start"), "word start")
                        word_end = _number(word.get("end"), "word end")
                    except ValueError:
                        continue
                    normalized_words.append({
                        "id": str(word.get("id", word.get("word_id", ""))),
                        "word": str(word.get("word", word.get("text", ""))),
                        "start": round(word_start, 3),
                        "end": round(word_end, 3),
                    })
                normalized_cue["words"] = normalized_words
            segment_fingerprint.append(normalized_cue)
        key = beat_render_cache_key(
            src, beat, {
                "renderer": "clipops-pilot-edit-v1",
                "render_settings": settings,
                "transcript_segments": segment_fingerprint,
            },
            source_sha256=digest,
        )
        dirname = f'{beat["id"]}-{key[:16]}'
        target = preview_root / dirname
        lock_path = preview_root / f".{dirname}.lock"
        if lock_path.is_symlink():
            raise ValueError("Beat preview lock cannot be a symlink")
        if target.is_symlink():
            raise ValueError("Beat preview cache entry cannot be a symlink")

        hit = False
        error = None
        try:
            with serialised(lock_path):
                manifest_path = target / "preview.json"
                media_path = target / "clip.mp4"
                srt_path = target / "clip.srt"
                vtt_path = target / "clip.vtt"
                if (target.is_dir() and not target.is_symlink()
                        and manifest_path.is_file() and not manifest_path.is_symlink()
                        and media_path.is_file() and not media_path.is_symlink()
                        and srt_path.is_file() and not srt_path.is_symlink()
                        and vtt_path.is_file() and not vtt_path.is_symlink()
                        and media_path.stat().st_size > 0
                        and srt_path.stat().st_size > 0
                        and vtt_path.stat().st_size > 0):
                    try:
                        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                        hit = manifest.get("cache_key") == key
                    except (OSError, ValueError, json.JSONDecodeError):
                        hit = False

                if not hit:
                    if target.exists():
                        if target.is_symlink() or not target.resolve().is_relative_to(preview_root):
                            raise ValueError("Invalid beat preview cache path")
                        if target.is_dir():
                            shutil.rmtree(target)
                        else:
                            target.unlink()
                    start = _number(beat.get("source_start"), "beat source start")
                    end = _number(beat.get("source_end"), "beat source end")
                    if start < 0 or end <= start or end > float(plan["source"]["duration"]) + 0.005:
                        raise ValueError("Beat preview source interval is invalid")
                    visible = beat.get("visible_ranges")
                    if not isinstance(visible, list) or not visible:
                        raise ValueError("Beat preview has no retained source ranges")
                    retained = []
                    for item in visible:
                        if not isinstance(item, dict):
                            raise ValueError("Beat preview retained range is invalid")
                        a = _number(item.get("source_start"), "retained start")
                        b = _number(item.get("source_end"), "retained end")
                        if a < start - 0.005 or b > end + 0.005 or b <= a:
                            raise ValueError("Beat preview retained range is outside its beat")
                        retained.append((a, b))
                    retained.sort()
                    cuts = []
                    cursor = start
                    for a, b in retained:
                        if a > cursor + 0.001:
                            cuts.append([cursor, a])
                        cursor = max(cursor, b)
                    if cursor < end - 0.001:
                        cuts.append([cursor, end])

                    temporary = Path(tempfile.mkdtemp(prefix=f".{dirname}.", dir=preview_root))
                    try:
                        output = temporary / "clip.mp4"
                        result = render_fn(
                            src, output, start, end, beat_segments,
                            remove_ranges=cuts,
                            **settings,
                        )
                        for required in (output, output.with_suffix(".srt"), output.with_suffix(".vtt")):
                            if required.is_symlink() or not required.is_file() or required.stat().st_size == 0:
                                raise RuntimeError("Beat renderer did not create a complete MP4/SRT/VTT preview")
                        metadata = {
                            "cache_key": key,
                            "beat_id": beat["id"],
                            "source_sha256": digest,
                            "renderer": "clipops-pilot-edit-v1",
                            "result": {
                                "duration": result.get("duration"),
                                "dimensions": result.get("dimensions"),
                                "encoder": result.get("encoder"),
                            } if isinstance(result, dict) else {},
                            "review_only": True,
                            "approved": False,
                            "final_export": False,
                        }
                        _atomic_write(temporary / "preview.json",
                                      json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")
                        os.chmod(output, 0o600)
                        os.chmod(output.with_suffix(".srt"), 0o600)
                        os.chmod(output.with_suffix(".vtt"), 0o600)
                        os.replace(temporary, target)
                    finally:
                        if temporary.exists():
                            shutil.rmtree(temporary, ignore_errors=True)
                    if not (target / "clip.mp4").is_file():
                        raise RuntimeError("Beat preview promotion failed")

            beat["preview_video"] = f"beat-previews/{dirname}/clip.mp4"
            beat["preview_srt"] = f"beat-previews/{dirname}/clip.srt"
            beat["preview_vtt"] = f"beat-previews/{dirname}/clip.vtt"
            beat["preview_render_key"] = key
            beat["preview_cache_hit"] = hit
            beat["preview_render_status"] = "cached" if hit else "rendered"
            cached += int(hit)
            completed.append(beat["id"])
        except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
            beat["preview_video"] = None
            beat["preview_render_key"] = key
            beat["preview_cache_hit"] = False
            beat["preview_render_status"] = "failed"
            beat["preview_render_error"] = str(exc)[:200]
            failures += 1

    return {
        "beat_count": len(plan["beats"]),
        "rendered_count": len(completed) - cached,
        "cached_count": cached,
        "failure_count": failures,
        "completed_beat_ids": completed,
        "preview_root": str(preview_root),
        "review_only": True,
        "approved": False,
        "final_export": False,
    }


def build_storyboard_html(plan: dict[str, Any]) -> str:
    title = html.escape(str(plan.get("source", {}).get("name") or "ClipOps storyboard"))
    cards = []
    for beat in plan.get("beats", []):
        preview = beat.get("visual_direction", {}).get("still_preview")
        image = (
            f'<img src="{html.escape(str(preview), quote=True)}" alt="Source frame for {html.escape(beat["id"], quote=True)}" loading="lazy">'
            if preview else '<div class="missing">Frame preview unavailable — inspect the source manually.</div>'
        )
        preview_video = beat.get("preview_video")
        video = (
            f'<video controls preload="metadata" src="{html.escape(str(preview_video), quote=True)}"></video>'
            if preview_video else ""
        )
        caption_links = []
        for field, label in (("preview_srt", "SRT captions"), ("preview_vtt", "WebVTT captions")):
            value = beat.get(field)
            if isinstance(value, str) and value:
                caption_links.append(
                    f'<a href="{html.escape(value, quote=True)}" download>{label}</a>'
                )
        caption_downloads = (
            '<p class="preview-links">' + " · ".join(caption_links) + "</p>"
            if caption_links else ""
        )
        warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in beat.get("warnings", []))
        cards.append(f"""
        <article class="beat">
          <header><strong>{html.escape(beat["id"])}</strong><span>{beat["timeline_start"]:.3f}–{beat["timeline_end"]:.3f}s on edited timeline</span></header>
          {video}
          {caption_downloads}
          {image}
          <p class="spoken" dir="auto">{html.escape(beat["text"])}</p>
          <dl><dt>Opening anchor</dt><dd>{html.escape(beat["anchor_id"])}</dd>
              <dt>Source interval</dt><dd>{beat["source_start"]:.3f}–{beat["source_end"]:.3f}s</dd>
              <dt>What moves</dt><dd>{html.escape(beat["visual_direction"]["what_moves"])}</dd>
              <dt>Cache fingerprint</dt><dd><code>{html.escape(str(beat.get("render_cache_key", "not calculated")))}</code></dd></dl>
          {f'<ul class="warnings">{warnings}</ul>' if warnings else ''}
          <p class="status">Proposal only · human review required</p>
        </article>""")
    if not cards:
        cards.append('<p class="missing">No transcript beats overlap the selected source interval.</p>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'">
<title>{title} — ClipOps storyboard</title>
<style>
:root{{color-scheme:dark;font:15px/1.5 system-ui,sans-serif;background:#101318;color:#edf1f6}}
body{{margin:0;padding:24px}}main{{max-width:1120px;margin:auto}}
h1{{font-size:24px}}.intro{{color:#aab4c2;max-width:760px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:16px;margin-top:24px}}
.beat{{background:#1a2029;border:1px solid #303a48;border-radius:14px;padding:14px;min-width:0}}
header{{display:flex;justify-content:space-between;gap:12px;align-items:center;color:#aab4c2;font-size:12px}}
header strong{{color:#fff;font-size:14px}}img,video{{display:block;width:100%;height:auto;max-height:420px;object-fit:contain;background:#080a0d;border-radius:8px;margin:12px 0}}
.spoken{{font-size:17px;white-space:pre-wrap;overflow-wrap:anywhere}}
.preview-links{{font-size:12px;margin:0 0 12px}}.preview-links a{{color:#a5d3ff}}
dl{{display:grid;grid-template-columns:110px 1fr;gap:5px 10px;font-size:12px;color:#aab4c2}}
dt{{color:#d9e1eb}}dd{{margin:0;overflow-wrap:anywhere}}code{{font-size:11px}}
.status{{border-top:1px solid #303a48;padding-top:10px;color:#92c8b2;font-size:12px}}
.warnings{{color:#f5c777;font-size:12px;padding-left:18px}}
.missing{{padding:35px 12px;text-align:center;color:#9aa5b4;background:#11161d;border-radius:8px}}
</style></head><body><main>
<h1>{title} — beat storyboard</h1>
<p class="intro">Source-anchored storyboard · {len(plan.get("beats", []))} beats · edited timeline {float(plan.get("timeline_duration", 0)):.2f}s.
This is a review artifact only. It does not change the edit, render final video or approve assets.</p>
<div class="grid">{"".join(cards)}</div>
</main></body></html>"""


def write_storyboard(source: str | Path, plan: dict[str, Any], output_directory: str | Path,
                     *, ffmpeg: str = "ffmpeg",
                     source_sha256: str | None = None) -> dict[str, Any]:
    """Write an offline HTML/JSON storyboard and cache one source still per beat."""
    src = Path(source).expanduser().resolve(strict=True)
    if not isinstance(plan, dict) or not isinstance(plan.get("beats"), list):
        raise ValueError("A valid beat storyboard plan is required")
    out = Path(output_directory).expanduser()
    if out.is_symlink():
        raise ValueError("Storyboard output directory cannot be a symlink")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    out = out.resolve(strict=True)
    frames = out / "frames"
    frames.mkdir(mode=0o700, exist_ok=True)
    if frames.is_symlink() or not frames.resolve().is_relative_to(out):
        raise ValueError("Storyboard frame directory is not a safe project path")
    cache_root = out / ".frame-cache"
    if cache_root.is_symlink():
        raise ValueError("Storyboard cache directory cannot be a symlink")
    cache_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not cache_root.resolve().is_relative_to(out):
        raise ValueError("Storyboard cache directory is not inside its project output")
    source_digest = source_sha256 or hash_file(src)
    if not re.fullmatch(r"[0-9a-f]{64}", source_digest):
        raise ValueError("Source SHA-256 must be 64 lowercase hexadecimal characters")
    cached_frames = 0
    preview_failures = 0

    for beat in plan["beats"]:
        if not isinstance(beat, dict) or not re.fullmatch(r"beat_[0-9a-f]{14}", str(beat.get("id", ""))):
            raise ValueError("Storyboard contains an invalid beat ID")
        timestamp = _timestamp_for(beat)
        if not math.isfinite(timestamp) or timestamp < 0:
            raise ValueError("Storyboard contains an invalid frame timestamp")
        frame_settings = {
            "kind": "clipops-storyboard-frame-v2",
            "beat_id": beat["id"],
            "timestamp": round(timestamp, 3),
            "width": 480,
        }
        encoded = json.dumps({
            "source_sha256": source_digest,
            "settings": frame_settings,
        }, sort_keys=True, separators=(",", ":"), allow_nan=False)
        key = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        filename = f'{beat["id"]}-{key[:14]}.jpg'
        frame_path = frames / filename
        hit = False

        try:
            # Serialize one cache key at a time so concurrent Studio requests
            # cannot read an incomplete JPEG or race to replace its final path.
            with serialised(frame_path.with_suffix(".lock")):
                hit = _valid_jpeg(frame_path)
                if not hit:
                    temporary = frames / f".{filename}.{uuid.uuid4().hex}.tmp.jpg"
                    try:
                        _extract_frame(src, timestamp, temporary, ffmpeg=ffmpeg)
                        if not _valid_jpeg(temporary):
                            raise RuntimeError("FFmpeg produced an invalid JPEG preview")
                        os.chmod(temporary, 0o600)
                        os.replace(temporary, frame_path)
                    finally:
                        temporary.unlink(missing_ok=True)
                if not _valid_jpeg(frame_path):
                    raise RuntimeError("Cached storyboard frame failed image validation")
            if not frame_path.resolve().is_relative_to(out):
                raise ValueError("Cached storyboard frame escaped the project output folder")
            beat["visual_direction"]["still_preview"] = f"frames/{frame_path.name}"
            beat["frame_cache_key"] = key
            beat["frame_cache_hit"] = hit
            cached_frames += int(hit)
        except (RuntimeError, OSError, ValueError) as exc:
            beat["visual_direction"]["still_preview"] = None
            beat["frame_cache_key"] = key
            beat["frame_cache_hit"] = False
            beat["preview_error"] = str(exc)[:180]
            preview_failures += 1

    manifest = out / "storyboard.json"
    index = out / "index.html"
    _atomic_write(manifest, json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(index, build_storyboard_html(plan))
    return {
        "index": str(index),
        "manifest": str(manifest),
        "beat_count": len(plan["beats"]),
        "frame_count": sum(bool(b["visual_direction"].get("still_preview")) for b in plan["beats"]),
        "cached_frames": cached_frames,
        "preview_failures": preview_failures,
        "external_calls": 0,
        "note": "Storyboard and cached still previews only. Final video remains on the existing approved FFmpeg render path.",
    }
