"""Round-4 studio tools service: wires round-1/2 modules to the UI/API.

Pure-ish dispatch layer so studio.py stays thin and every tool is testable
without HTTP. Errors are mapped to client-understandable payloads
(what happened / what to do / what was saved); stack traces never leave
the server (studio.py logs them).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import clipops_accessibility as accessibility
import clipops_audio_qc as audio_qc
import clipops_bilingual as bilingual
import clipops_broll as broll
import clipops_caption_qc as caption_qc
import clipops_delivery_pack as delivery_pack
import clipops_estimator as estimator
import clipops_health as health
import clipops_hooks as hooks_mod
import clipops_moments as moments
import clipops_posting as posting
import clipops_presets as presets
import clipops_queue as queue_mod
import clipops_templates as templates
import clipops_thumbnails as thumbnails
import clipops_tighten as tighten
import clipops_transcript_edit as transcript_edit
import clipops_reframe as reframe
import clipops_caption_styles as caption_styles
import clipops_brand as brand_mod
import clipops_proxy as proxy_mod
import clipops_approval as approval_mod
import clipops_watermark as watermark_mod
import clipops_archive as archive_mod
import clipops_autosave as autosave_mod
import clipops_cache as cache_mod
import clipops_beats
import clipops_social_intel
import clipops_local_ai
import clipops_astra_workflow as astra_mod
import clipops_update as update_mod
import clipops_config as config_mod
import clipops_instruction as instruction_mod
import clipops_social as social_mod

TOOLS = ("health", "presets", "caption-qc", "hooks", "tighten", "audio-qc",
         "thumbnails", "posting", "moments", "broll", "bilingual",
         "accessibility", "estimator", "templates", "queue", "delivery-pack",
         "transcript-edit", "reframe", "caption-ass", "brand-check",
         "proxy-generate", "approval-pack", "watermark-plan", "archive-restore",
         "autosave", "render-cache", "storyboard", "beat-preview", "astra-review",
         "social-intel", "local-ai", "ai-creative", "update-check", "config-logging",
         "instruction-plan", "social-pack", "meta-pack", "loop-plan")
PRESET_NAMES = tuple(presets.PRESETS)

_AUTOSAVERS = {}


def _tool_dir(root, project):
    if root is None or not isinstance(project, dict):
        raise ValueError("This tool needs an open local project")
    project_id = str(project.get("id", ""))
    if not re.fullmatch(r"[a-f0-9]{32}", project_id):
        raise ValueError("The current project ID is invalid")
    project_root = Path(root).resolve() / project_id
    if not project_root.is_dir() or project_root.is_symlink():
        raise FileNotFoundError("Project folder is unavailable")
    directory = project_root / ".clipops-tools"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or not directory.resolve().is_relative_to(project_root):
        raise ValueError("Tool output directory is not a safe project path")
    return directory


def _artifact(directory, name, label):
    path = (Path(directory) / name).resolve()
    if not path.is_file() or Path(directory).resolve() not in path.parents:
        raise ValueError("Generated artifact was not found in the project tools folder")
    base = next((parent for parent in (Path(directory).resolve(), *Path(directory).resolve().parents)
                 if parent.name == ".clipops-tools"), Path(directory).resolve())
    return {"name": path.name, "label": label,
            "url": path.relative_to(base).as_posix(), "bytes": path.stat().st_size}


def _project_snapshot(project):
    # Keep editorial/recovery state while excluding host paths and render bundles.
    allowed = {"id", "name", "status", "style", "platform", "audience", "resolution",
               "framing", "candidate_count", "rendered_count", "approved_count",
               "created_at", "updated_at"}
    snapshot = {key: project[key] for key in allowed if key in project}
    source = project.get("source") or {}
    if isinstance(source, dict):
        snapshot["source"] = {key: source[key] for key in
                              ("name", "duration", "dimensions", "size_bytes", "sha256")
                              if key in source}
    safe_clip_fields = ("id", "start", "end", "score", "rationale", "title",
                        "description", "cta", "preview", "review", "editor",
                        "selection_edited", "remove_ranges", "punch_ins")
    snapshot["candidates"] = [
        {key: clip[key] for key in safe_clip_fields if key in clip}
        for clip in project.get("candidates", []) if isinstance(clip, dict)]
    safe_segment_fields = ("start", "end", "text", "speaker", "words")
    snapshot["segments"] = [
        {key: segment[key] for key in safe_segment_fields if key in segment}
        for segment in project.get("segments", []) if isinstance(segment, dict)]
    brand = project.get("brand") or {}
    if isinstance(brand, dict):
        snapshot["brand"] = {key: brand[key] for key in
                             ("text", "background", "font", "logo_corner",
                              "logo_w", "logo_h") if key in brand}
    snapshot["edits"] = [
        {key: item[key] for key in ("at", "candidate", "fields")
         if key in item}
        for item in project.get("edits", []) if isinstance(item, dict)]
    return snapshot


def schedule_project_autosave(root, project):
    """Debounce a safe local recovery snapshot after successful project edits."""
    directory = _tool_dir(root, project)
    key = str(directory.resolve())
    autosaver = _AUTOSAVERS.get(key)
    if autosaver is None:
        autosaver = autosave_mod.Autosaver(directory / "recovery", interval_seconds=30)
        _AUTOSAVERS[key] = autosaver
    autosaver.schedule(_project_snapshot(project))
    return {"scheduled": True, "interval_seconds": autosaver.interval}


def cancel_project_autosave(root, project_id):
    """Cancel pending autosave work when the project is explicitly deleted."""
    project_root = Path(root).resolve() / str(project_id)
    directory = project_root / ".clipops-tools"
    key = str(directory.resolve())
    autosaver = _AUTOSAVERS.pop(key, None)
    if autosaver is not None:
        autosaver.cancel()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- client-understandable errors (round 3 #5) ---------------------------
_FIXES = [
    (r"ffmpeg|ffprobe", "Install ffmpeg (Windows: winget install Gyan.FFmpeg · macOS: brew install ffmpeg · Ubuntu: sudo apt-get install ffmpeg), then run Health check."),
    (r"not found|no such|unavailable|missing", "Refresh the project list; if it persists, re-import the footage."),
    (r"busy|already.*running|queue is full", "Wait for the current job to finish, then try again."),
    (r"disk|space|storage", "Free disk space, then retry. Nothing was overwritten."),
    (r"permission|rights|approval", "Confirm editorial review and media rights for this clip first."),
    (r"unknown|invalid|choose|provide|expected", "Check the highlighted fields and try again."),
    (r"font", "Run Health check; it names a working caption font or the install fix."),
]


def _redact_paths(text):
    # Handle Windows extended-length, UNC, drive (both \ and /), and POSIX paths
    # including spaces up to common delimiters.
    text = re.sub(r"\\\\\?\\[A-Za-z]:\\(?:[^\"'<>|\r\n]*?\.(?:mp4|mov|mkv|webm|json|srt|vtt|ass|wav|mp3|zip|py|exe|txt|log|png|jpg|ttf|otf)\b|[^\s\"'<>|]+)", "[local file]", text, flags=re.I)
    text = re.sub(r"\\\\[^\\/\s\"'<>|]+[\\/][^\r\n\"'<>|]*?(?:\.(?:mp4|mov|mkv|webm|json|srt|vtt|ass|wav|mp3|zip|py|exe|txt|log|png|jpg|ttf|otf)\b|(?=\s+(?:and|or|to|from|for|in|at|with)\b|[\"'<>|\r\n]|$))", "[local file]", text, flags=re.I)
    text = re.sub(r"[A-Za-z]:[\\/][^\r\n\"'<>|]*?(?:\.(?:mp4|mov|mkv|webm|json|srt|vtt|ass|wav|mp3|zip|py|exe|txt|log|png|jpg|ttf|otf)\b|(?=\s+(?:and|or|to|from|for|in|at|with)\b|[\"'<>|\r\n]|$))", "[local file]", text, flags=re.I)
    text = re.sub(r"[A-Za-z]:[\\/][^\s\"'<>|]+", "[local file]", text)
    text = re.sub(r"\\\\[^\s\"'<>|]+", "[local file]", text)
    text = re.sub(r"(/[\w.\-]+)+", "[local file]", text)
    return text


def friendly_error(exc, *, saved="Your project and previous exports were not changed."):
    raw_message = str(exc).splitlines()[0][:300] if str(exc).strip() else "Something went wrong."
    # Match remediation guidance before redacting local paths (e.g., C:\tools\ffmpeg.exe).
    fix = next((f for pattern, f in _FIXES if re.search(pattern, raw_message, re.I)),
               "Try again; if it repeats, run Health check and share its report.")
    message = _redact_paths(raw_message)
    return {"error": message, "what_happened": message, "what_to_do": fix,
            "what_was_saved": saved}


# --- export history (round 3 #10) ----------------------------------------
class ExportHistory:
    def __init__(self, root):
        self.path = Path(root) / ".clipops-export-history.json"

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def record(self, *, project_id, project_name, preset, profile, clip_ids, files):
        entry = {"id": uuid.uuid4().hex[:12], "at": _now(),
                 "project_id": project_id, "project_name": project_name,
                 "preset": preset, "profile": profile,
                 "clip_ids": list(clip_ids), "files": list(files)}
        rows = self._load()
        rows.append(entry)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf8") as fh:
                json.dump(rows[-200:], fh, ensure_ascii=False)
            os.replace(tmp, self.path)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return entry

    def list(self, project_id=None):
        rows = self._load()
        if project_id:
            rows = [r for r in rows if r.get("project_id") == project_id]
        return list(reversed(rows))


# --- archived projects (round 3 #7) --------------------------------------
class ArchiveStore:
    def __init__(self, root):
        self.path = Path(root) / ".clipops-archived.json"

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf8"))
            return set(data) if isinstance(data, list) else set()
        except (OSError, ValueError):
            return set()

    def set_archived(self, project_id, archived):
        ids = self._load()
        (ids.add if archived else ids.discard)(project_id)
        data = json.dumps(sorted(ids))
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf8") as fh:
                fh.write(data)
            os.replace(tmp, self.path)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return sorted(ids)

    def archived_ids(self):
        return self._load()


def duplicate_project(root, engine, project_id):
    """Copy a project directory under a fresh id; approvals reset so a
    duplicate can never silently inherit delivery rights."""
    src = Path(root) / project_id
    if not src.is_dir() or src.is_symlink():
        raise FileNotFoundError("Project was not found")
    new_id = uuid.uuid4().hex
    dest = Path(root) / new_id
    shutil.copytree(src, dest, symlinks=False)
    # Edit-history snapshots belong to the original project id and must not
    # be copied into a new project whose identity has changed.
    copied_history = dest / ".clipops-history"
    if copied_history.is_symlink():
        shutil.rmtree(dest, ignore_errors=True)
        raise ValueError("Refusing to duplicate a project with linked history.")
    if copied_history.is_dir():
        shutil.rmtree(copied_history)
    state_path = dest / "project.json"
    if not state_path.exists():  # fall back to engine's file name discovery
        candidates = list(dest.glob("*.json"))
        state_path = next((c for c in candidates if c.name.startswith("project")),
                          candidates[0] if candidates else state_path)
    state = json.loads(state_path.read_text(encoding="utf8"))
    state["id"] = new_id
    state["name"] = (str(state.get("name", "Project")) + " (copy)")[:180]
    state["created_at"] = state["updated_at"] = _now()
    for clip in state.get("candidates", []):
        clip["review"] = "pending"
        clip["approval"] = None
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf8")
    return {"id": new_id, "name": state["name"],
            "note": "Approvals reset to pending on the copy."}


# --- tool dispatch (round 3 #1) ------------------------------------------
def _cues(project, clip=None):
    """Cues for tools; clip-scoped cues are clamped and rebased to 0 so
    sidecars (SRT/VTT/ASS) align with the exported clip file, not the
    source timeline."""
    rows = (project or {}).get("segments", []) or []
    out = []
    for r in rows:
        start, end = float(r["start"]), float(r["end"])
        words = r.get("words") or []
        if clip:
            if end <= clip["start"] or start >= clip["end"]:
                continue
            start = max(start, float(clip["start"])) - float(clip["start"])
            end = min(end, float(clip["end"])) - float(clip["start"])
            words = [{"word": w.get("word", w.get("text", "")),
                      "start": max(0.0, float(w["start"]) - float(clip["start"])),
                      "end": max(0.0, min(float(w["end"]), float(clip["end"])) - float(clip["start"]))}
                     for w in words
                     if float(w["end"]) > clip["start"]
                     and float(w["start"]) < clip["end"]]
        cue = {"start": round(start, 3), "end": round(end, 3),
               "text": str(r.get("text", ""))}
        if words:
            cue["words"] = words
        out.append(cue)
    return out


def _words(project, clip=None):
    words = []
    for row in project.get("segments", []) or []:
        for w in row.get("words", []) or []:
            words.append({"word": w.get("word", w.get("text", "")),
                          "start": float(w["start"]), "end": float(w["end"])})
    if not words:  # approximate from cues, labelled by caller
        for cue in _cues(project, clip):
            parts = cue["text"].split()
            if not parts:
                continue
            step = (cue["end"] - cue["start"]) / len(parts)
            words += [{"word": p, "start": cue["start"] + i * step,
                       "end": cue["start"] + (i + 1) * step}
                      for i, p in enumerate(parts)]
        return words, True
    if clip:
        words = [w for w in words if clip["start"] <= w["start"] < clip["end"]]
    return words, False


def _preset(options, project=None):
    name = options.get("preset") or (project or {}).get("platform") or "reels"
    if name not in presets.PRESETS:
        name = "reels"
    return name


def run_tool(tool, *, project=None, clip=None, options=None, root=None,
             media_path=None, rendered_paths=()):
    """Dispatch one tool. Returns JSON-serialisable dict with plain summary."""
    if tool not in TOOLS:
        raise ValueError(f"Unknown tool {tool!r}; choose from {list(TOOLS)}")
    options = options or {}
    started = time.perf_counter()
    preset_name = _preset(options, project)
    profile = options.get("profile", "final")
    if profile not in presets.PROFILES:
        raise ValueError("profile must be 'final' or 'preview'")
    result, summary = {}, ""
    if tool == "health":
        result = health.health_check(root=root)
        summary = "All checks passed." if result["ok"] else "Some checks failed — see fixes."
    elif tool == "presets":
        args, report = presets.ffmpeg_args(preset_name, profile)
        result = {"presets": {n: vars(p) for n, p in presets.PRESETS.items()},
                  "selected": report, "ffmpeg_args": args}
        summary = f"{preset_name} {report['width']}×{report['height']} · {report['quality_note']}"
    elif tool == "caption-qc":
        cues = options.get("cues") or _cues(project, clip)
        result = caption_qc.check_captions(
            cues, preset=presets.get_preset(preset_name),
            text_color=options.get("text_color"),
            background_color=options.get("background_color"))
        summary = (f"{result['checked']} captions checked: "
                   + ("all legible." if result["ok"]
                      else f"{len(result['issues'])} issue(s) to fix."))
    elif tool == "hooks":
        text = " ".join(c["text"] for c in _cues(project, clip))
        result = hooks_mod.generate_hooks(text, topic=options.get("topic", ""))
        summary = f"{len(result['hooks'])} hook options (heuristics, offline)."
    elif tool == "tighten":
        words, approx = _words(project, clip)
        result = tighten.propose_tighten(words)
        result["word_timings_approximate"] = approx
        summary = (f"{len(result['cuts'])} tighten proposals, saves "
                   f"{result['saved_seconds']}s. Proposal only — you approve cuts.")
    elif tool == "audio-qc":
        if not media_path:
            raise ValueError("Audio QC needs a rendered clip or source file")
        result = audio_qc.analyze_audio(media_path, preset=preset_name)
        summary = "Audio QC: " + ("pass" if result.get("ok") else "see report")
    elif tool == "thumbnails":
        if not media_path:
            raise ValueError("Thumbnails need a rendered clip or source file")
        duration = float(options.get("duration") or
                         (clip["end"] - clip["start"] if clip else 30))
        with tempfile.TemporaryDirectory(prefix="clipops-thumbs-") as tmp:
            pack = thumbnails.build_thumbnail_pack(
                media_path, tmp, duration=duration,
                headlines=options.get("headlines", ()))
            result = {**pack, "note": "Frames generated in a temp folder for "
                      "review; sizes/headlines below. Delivery pack keeps finals."}
        summary = f"{len(result['frames'])} thumbnail candidates."
    elif tool == "posting":
        title = options.get("title") or (clip or {}).get("title") or \
            (project or {}).get("name", "Clip")
        hook = ""
        text = " ".join(c["text"] for c in _cues(project, clip))
        if text:
            hook = hooks_mod.generate_hooks(text, count=1)["hooks"][0]["text"]
        result = posting.build_posting_pack(
            preset_name if preset_name in posting.WINDOWS else "reels",
            title=title, hook=hook, topic=options.get("topic", ""))
        summary = "Posting copy ready. Nothing was posted."
    elif tool == "moments":
        result = moments.propose_clips(
            _cues(project), count=int(options.get("count", 3)),
            min_seconds=float(options.get("min_seconds", 15)),
            max_seconds=float(options.get("max_seconds", 60)))
        summary = f"{len(result['clips'])} clip proposals (heuristics — you pick)."
    elif tool == "broll":
        result = broll.suggest_broll(_cues(project, clip))
        items = result.get("suggestions", result.get("items", []))
        summary = f"{len(items)} B-roll / punch-in suggestions."
    elif tool == "bilingual":
        cues = _cues(project, clip)
        wrapped = bilingual.wrap_cues(cues)
        result = {"rtl": bilingual.check_rtl(cues),
                  "wrapped_cues": wrapped["cues"],
                  "wrapped_rtl_check": wrapped["rtl_check"],
                  "arabic_cues": sum(1 for c in cues if bilingual.is_arabic(c["text"])),
                  "checked": len(cues)}
        summary = f"{result['checked']} cues, {result['arabic_cues']} Arabic; RTL check done."
    elif tool == "accessibility":
        cues = _cues(project, clip)
        result = {"srt": accessibility.to_srt(cues),
                  "vtt": accessibility.to_vtt(cues),
                  "transcript": accessibility.transcript_doc(cues),
                  "caption_qc": caption_qc.check_captions(cues)}
        summary = "SRT, VTT and transcript generated."
    elif tool == "estimator":
        duration = float(options.get("duration") or
                         (clip["end"] - clip["start"] if clip else 30))
        result = estimator.estimate(duration, preset=preset_name, profile=profile,
                                    encoder=options.get("encoder", "cpu"))
        summary = (f"Estimate: ~{result['estimated_render_seconds']}s render, "
                   f"~{result['estimated_size_mb']} MB (estimate only).")
    elif tool == "templates":
        directory = Path(root) / "templates" if root else Path(tempfile.gettempdir())
        directory.mkdir(parents=True, exist_ok=True)
        if options.get("save"):
            saved = templates.save_template(directory, options["save"])
            result = {"saved": str(Path(saved).name)}
            summary = "Template saved."
        else:
            result = {"templates": templates.list_templates(directory)}
            summary = f"{len(result['templates'])} saved template(s)."
    elif tool == "queue":
        path = Path(root) / ".clipops-batch-queue.json" if root else None
        if not path or not path.exists():
            result = {"jobs": [], "note": "No batch queue file yet; renders use the studio queue."}
        else:
            q = queue_mod.BatchQueue(path)
            result = {"jobs": q.state["jobs"], "summary_counts": q.summary()}
        summary = f"{len(result['jobs'])} queued job(s)."
    elif tool == "delivery-pack":
        if not rendered_paths:
            raise ValueError("Delivery pack needs at least one rendered, approved clip")
        with tempfile.TemporaryDirectory(prefix="clipops-pack-") as tmp:
            pack = delivery_pack.build_pack(
                list(rendered_paths), tmp,
                caption_text=" ".join(c["text"] for c in _cues(project, clip)),
                hashtags=options.get("hashtags", ()))
            result = {"files": pack.get("written", []),
                      "skipped": pack.get("skipped", []),
                      "note": "Pack built and verified in temp; use Export center ZIP for the kept copy."}
        summary = f"Delivery pack verified: {len(result['files'])} file(s)."
    elif tool == "transcript-edit":
        words, approximate = _words(project, clip)
        indexes = options.get("delete_indexes", [])
        ranges = options.get("delete_ranges", [])
        if not isinstance(indexes, list) or any(type(i) is not int or i < 0 for i in indexes):
            raise ValueError("Word indexes must be a list of zero-based non-negative integers")
        if any(index >= len(words) for index in indexes):
            raise ValueError(f"Word indexes must be below {len(words)} for this clip")
        if not isinstance(ranges, list) or any(
                not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(not isinstance(v, (int, float)) or isinstance(v, bool)
                       or not math.isfinite(v) for v in pair)
                or pair[0] < 0 or pair[1] <= pair[0]
                or pair[1] > float((project or {}).get("source", {}).get("duration", 0))
                for pair in ranges):
            raise ValueError("Delete ranges must be finite source-second pairs inside the source")
        result = transcript_edit.keep_ranges(words, delete_indexes=indexes, delete_ranges=ranges)
        result["word_timings_approximate"] = approximate
        result["note"] = "Preview only. The source transcript and project were not changed."
        summary = (f"{len(result['keep'])} retained speech ranges; "
                   f"{len(result['dropped_slivers'])} short fragments dropped. "
                   "Review the proposal before applying edits.")
    elif tool == "reframe":
        dimensions = (project or {}).get("source", {}).get("dimensions")
        if isinstance(dimensions, dict):
            src_w, src_h = dimensions.get("width"), dimensions.get("height")
        elif isinstance(dimensions, (list, tuple)) and len(dimensions) == 2:
            src_w, src_h = dimensions
        else:
            src_w = src_h = None
        if not isinstance(src_w, (int, float)) or not isinstance(src_h, (int, float)):
            raise ValueError("Source dimensions are unavailable; refresh the project analysis first")
        focal_x = float(options.get("focal_x", 0.5))
        focal_y = float(options.get("focal_y", 0.5))
        if (not math.isfinite(focal_x) or not math.isfinite(focal_y)
                or not 0 <= focal_x <= 1 or not 0 <= focal_y <= 1):
            raise ValueError("Focal point coordinates must be between 0 and 1")
        crop = reframe.crop_window(int(src_w), int(src_h),
                                   focal_x=focal_x, focal_y=focal_y)
        scenes = (reframe.detect_scenes(media_path)
                  if media_path else {"cuts": [], "skipped": True,
                                      "reason": "source media path unavailable"})
        result = {"crop": crop, "scene_detection": scenes,
                  "note": "Crop uses the selected/manual focal point. No face model is bundled; no edit was applied."}
        summary = (f"9:16 crop proposal {crop['width']}×{crop['height']} at "
                   f"x={crop['x']}, y={crop['y']}; {len(scenes.get('cuts', []))} scene transition(s).")
    elif tool == "caption-ass":
        cues = _cues(project, clip)  # words already rebased with cues
        style = options.get("caption_style", "bold_punch")
        if style not in caption_styles.STYLES:
            raise ValueError(f"Choose one of {sorted(caption_styles.STYLES)}")
        preset = presets.get_preset(preset_name)
        content = caption_styles.build_ass(cues, style=style,
                                           width=preset.width, height=preset.height)
        directory = _tool_dir(root, project)
        filename = f"captions-{style}.ass"
        (directory / filename).write_text(content, encoding="utf-8")
        result = {"style": style, "cue_count": len(cues),
                  "resolution": [preset.width, preset.height],
                  "artifact": _artifact(directory, filename, "Download ASS captions")}
        summary = f"ASS captions generated for {len(cues)} cue(s) using {style}. No render was changed."
    elif tool == "brand-check":
        template = (project or {}).get("brand") or {}
        if not isinstance(template, dict):
            raise ValueError("The project brand kit is invalid")
        corner = options.get("logo_corner", "top-right")
        watermark = options.get("watermark", False)
        try:
            logo_w = float(options.get("logo_w", 0.18))
            logo_h = float(options.get("logo_h", 0.08))
        except (TypeError, ValueError) as exc:
            raise ValueError("Logo dimensions must be numeric frame fractions") from exc
        if corner not in brand_mod.CORNERS:
            raise ValueError(f"Logo corner must be one of {brand_mod.CORNERS}")
        if (not math.isfinite(logo_w) or not math.isfinite(logo_h)
                or not 0 < logo_w <= 0.5 or not 0 < logo_h <= 0.5):
            raise ValueError("Logo width and height must be finite fractions greater than 0 and at most 0.5")
        if type(watermark) is not bool:
            raise ValueError("Brand watermark option must be true or false")
        result = brand_mod.check_brand(
            template, preset=preset_name, logo_corner=corner,
            logo_w=logo_w, logo_h=logo_h, watermark=watermark)
        result["note"] = "Validation report only. No logo, font, color, or watermark was changed."
        summary = ("Brand kit checks passed." if result["ok"]
                   else f"{len(result['issues'])} brand issue(s) need review.")
    elif tool == "proxy-generate":
        if not media_path:
            raise ValueError("Proxy generation needs the original source file")
        directory = _tool_dir(root, project) / "proxies"
        outcome = proxy_mod.make_proxy(media_path, directory)
        result = {key: value for key, value in outcome.items()
                  if key not in ("proxy", "original")}
        if not outcome.get("skipped") and outcome.get("proxy"):
            proxy_name = Path(outcome["proxy"]).name
            result["proxy_artifact"] = _artifact(directory, proxy_name, "Download speed-first proxy")
            # Explicitly verify that the final source mapping resolves to the original.
            result["final_export_source"] = Path(
                proxy_mod.final_export_source(outcome)).name
        summary = ("Proxy generated. It is speed-first only; all final exports remain from the original."
                   if not outcome.get("skipped") else
                   "Proxy generation skipped; the original remains the final-export source.")
    elif tool == "approval-pack":
        if not media_path or not clip or not clip.get("rendered"):
            raise ValueError("Render the selected candidate before creating its approval pack")
        directory = _tool_dir(root, project)
        clip_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(clip.get("id", "clip")))[:40]
        preview_name = f"approval-{clip_id}-preview{Path(media_path).suffix.lower()}"
        preview_path = directory / preview_name
        if preview_path.exists():
            preview_path.unlink()
        try:
            # Same-volume hard link avoids duplicating a potentially large render.
            os.link(media_path, preview_path)
        except OSError as exc:
            raise ValueError("Could not create a same-volume approval preview link; no media copy was made") from exc
        pack = approval_mod.build_approval_pack(
            preview_path, directory, title=str(clip.get("title") or "Clip preview"),
            note="Review copy only. Watermarking is not applied by this approval pack.")
        page_name = Path(pack["page"]).name
        notes_name = Path(pack["notes"]).name
        # Keep the tool-specific page names stable for this candidate.
        if page_name != f"approval-{clip_id}.html":
            target_page = directory / f"approval-{clip_id}.html"
            Path(pack["page"]).replace(target_page)
            page_name = target_page.name
        if notes_name != f"approval-{clip_id}-notes.txt":
            target_notes = directory / f"approval-{clip_id}-notes.txt"
            Path(pack["notes"]).replace(target_notes)
            notes_name = target_notes.name
        result = {"external_calls": 0, "video": preview_name,
                  "artifacts": [_artifact(directory, page_name, "Open approval page"),
                                _artifact(directory, notes_name, "Download approval notes"),
                                _artifact(directory, preview_name, "Download linked preview")],
                  "note": "Static local approval pack. No approval was granted and no message was sent."}
        summary = "Local approval pack created; reviewer action is still required."
    elif tool == "watermark-plan":
        watermark_final = options.get("watermark_final", False)
        if type(watermark_final) is not bool:
            raise ValueError("watermark_final must be true or false")
        watermark_text = options.get("watermark_text", "PREVIEW")
        if (not isinstance(watermark_text, str) or not watermark_text.strip()
                or len(watermark_text) > 40
                or any(ord(char) < 32 for char in watermark_text)):
            raise ValueError("Watermark text must be 1–40 printable characters")
        result = watermark_mod.render_plan(
            profile, watermark_text=watermark_text.strip(),
            watermark_final=watermark_final)
        result["plan_only"] = True
        result["note"] = "Filter plan only; it has not been applied to an existing render."
        summary = ("Watermark filter plan prepared: " + result["note"] +
                   " Final exports stay clean unless explicitly opted in.")
    elif tool == "archive-restore":
        directory = _tool_dir(root, project)
        backup_dir = directory / "archives"
        backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        snapshot = directory / "project-snapshot.json"
        snapshot.write_text(json.dumps(_project_snapshot(project), ensure_ascii=False,
                                       indent=2), encoding="utf-8")
        sidecars = directory / "archive-sidecars"
        sidecars.mkdir(mode=0o700, parents=True, exist_ok=True)
        cues = _cues(project)
        srt_path, vtt_path = sidecars / "captions.srt", sidecars / "captions.vtt"
        srt_path.write_text(accessibility.to_srt(cues), encoding="utf-8")
        vtt_path.write_text(accessibility.to_vtt(cues), encoding="utf-8")
        archived = archive_mod.archive_project(
            [(snapshot, "project-snapshot.json"), (srt_path, "captions.srt"),
             (vtt_path, "captions.vtt")], backup_dir,
            name=f"clipops-{project['id']}-{uuid.uuid4().hex[:8]}")
        restore_dir = directory / "restored" / uuid.uuid4().hex
        restored = archive_mod.restore_archive(archived["archive"], restore_dir)
        archive_name = Path(archived["archive"]).name
        result = {"archive": _artifact(backup_dir, archive_name, "Download verified project backup"),
                  "files": archived["files"], "restore": restored,
                  "restore_folder": restore_dir.relative_to(directory).as_posix(),
                  "scope": "Project metadata and SRT/VTT caption sidecars only. Source and rendered video files are not included."}
        summary = ("Backup created and SHA-256 restore verified in a new folder; "
                   "no existing files were overwritten. Source/render video excluded.")
    elif tool == "autosave":
        directory = _tool_dir(root, project)
        key = str(directory.resolve())
        autosaver = _AUTOSAVERS.get(key)
        if autosaver is None:
            autosaver = autosave_mod.Autosaver(directory / "recovery", interval_seconds=30)
            _AUTOSAVERS[key] = autosaver
        snapshot = _project_snapshot(project)
        saved_path = autosaver.save_now(snapshot)
        recovery = autosaver.recovery_candidate()
        result = {"saved": bool(recovery), "saved_at": recovery.get("saved_at") if recovery else None,
                  "recovery_available": bool(recovery), "auto_interval_seconds": 30,
                  "artifact": _artifact(saved_path.parent, saved_path.name, "Download autosave recovery snapshot"),
                  "note": "Recovery is offered for inspection; it is never auto-applied over the active project."}
        summary = "Local recovery snapshot saved. Nothing was automatically restored."
    elif tool == "astra-review":
        if root is None or not isinstance(project, dict):
            raise ValueError("Astra 6.3 review needs an open local project")
        project_id = str(project.get("id", ""))
        if not re.fullmatch(r"[a-f0-9]{32}", project_id):
            raise ValueError("The current project ID is invalid")
        project_dir = Path(root).expanduser().resolve() / project_id
        if project_dir.is_symlink() or not project_dir.is_dir():
            raise FileNotFoundError("Astra project folder is unavailable")
        project_tools = _tool_dir(root, project)
        report_root = project_tools / "astra-reports"
        if report_root.is_symlink():
            raise ValueError("Astra report root cannot be a symlink")
        report_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not report_root.resolve().is_relative_to(project_tools.resolve()):
            raise ValueError("Astra report root escaped the private project tools folder")
        project_reports = report_root
        report = astra_mod.build_review(
            project_dir,
            generated_count=max(0, min(8, int(options.get("generated_count", 5)))),
        )
        report_directory = project_reports / uuid.uuid4().hex
        report_directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        clipops_beats._atomic_write(
            report_directory / "astra_clipops_review.json",
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        )
        clipops_beats._atomic_write(
            report_directory / "astra_clipops_review.md",
            astra_mod.render_markdown(report),
        )
        result = {
            "engine": report["engine"],
            "decision": report["decision"],
            "candidate_count": report["candidate_count"],
            "human_review_required": True,
            "project_files_modified": False,
            "network_calls": False,
            "model_calls": False,
            "rendered": False,
            "approval_granted": False,
            "published": False,
            "artifacts": [
                _artifact(report_directory, "astra_clipops_review.md", "Open Astra 6.3 review"),
                _artifact(report_directory, "astra_clipops_review.json", "Download Astra 6.3 JSON"),
            ],
            "note": (
                "Deterministic transcript-evidence review only. The report is outside the project folder. "
                "It does not mutate project data, call a model, render, approve or publish."
            ),
        }
        summary = (
            f"Astra 6.3 reviewed {report['candidate_count']} candidate(s): {report['decision']}. "
            "Human editorial review is still required."
        )
    elif tool == "beat-preview":
        if not media_path:
            raise ValueError("Beat preview rendering needs the original source file")
        source = (project or {}).get("source") or {}
        plan = clipops_beats.build_storyboard_plan(
            (project or {}).get("segments", []) or [],
            source_duration=source.get("duration"),
            clip=clip,
            source_name=str(source.get("name") or Path(media_path).name),
        )
        brand = (project or {}).get("brand") or {}
        safe_brand = {
            key: brand[key] for key in
            ("font", "accent", "text", "background", "speaker_colors")
            if key in brand
        } if isinstance(brand, dict) else {}
        requested_framing = (project or {}).get("framing") or "contain"
        supported_framings = {"contain", "crop", "faces", "speaker", "split"}
        preview_framing = (
            requested_framing if requested_framing in supported_framings else "contain"
        )
        preview_settings = {
            "style": (project or {}).get("style") or "podcast",
            "platform": (project or {}).get("platform") or "shorts",
            "resolution": 720,
            "framing": preview_framing,
            "brand": safe_brand,
            "speaker_positions": (project or {}).get("speaker_positions") or {},
            "cleanup": bool((project or {}).get("cleanup", False)),
            "push_in": False,
            "encoder": options.get("encoder", "auto"),
        }
        source_digest = cache_mod.hash_file(media_path)
        base = _tool_dir(root, project)
        storyboard_root = base / "storyboards"
        storyboard_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if storyboard_root.is_symlink() or not storyboard_root.resolve().is_relative_to(base.resolve()):
            raise ValueError("Storyboard folder is not a safe project path")
        directory = storyboard_root / plan["plan_id"]
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.is_symlink() or not directory.resolve().is_relative_to(storyboard_root.resolve()):
            raise ValueError("Storyboard output folder is not a safe project path")
        previews = clipops_beats.render_beat_previews(
            media_path, plan, (project or {}).get("segments", []) or [],
            directory, preview_settings, source_sha256=source_digest,
        )
        preview = clipops_beats.write_storyboard(
            media_path, plan, directory, source_sha256=source_digest,
        )
        result = {
            "plan_id": plan["plan_id"],
            **previews,
            "requested_framing": requested_framing,
            "preview_framing": preview_framing,
            "framing_fallback_applied": requested_framing != preview_framing,
            "frame_count": preview["frame_count"],
            "cached_frames": preview["cached_frames"],
            "preview_failures": preview["preview_failures"],
            "timeline_duration": plan["timeline_duration"],
            "human_approval_required": True,
            "edits_applied": False,
            "final_video_rendered": False,
            "external_calls": 0,
            "artifacts": [
                _artifact(directory, "index.html", "Open beat preview review"),
                _artifact(directory, "storyboard.json", "Download beat preview manifest"),
            ],
            "note": (
                "Each beat is encoded separately by ClipOps' existing FFmpeg editor renderer and cached by "
                "source, beat ranges and render settings. These are 720p review previews, not final deliverables; "
                "they do not add HyperFrames motion graphics, change the project, approve clips or replace final QC."
            ),
        }
        summary = (
            f"Rendered {previews['rendered_count']} beat preview(s), reused {previews['cached_count']} cached preview(s), "
            f"and encountered {previews['failure_count']} preview failure(s). Human review required."
        )
    elif tool == "social-intel":
        if root is None or not isinstance(project, dict):
            raise ValueError("Daily social intelligence needs an open local project")
        directory = _tool_dir(root, project) / "social-intel"
        report = clipops_social_intel.run_daily(
            root,
            output_directory=directory,
            fetch_public_feeds=bool(options.get("fetch", True)),
        )
        result = {
            **report,
            "artifacts": [
                _artifact(directory, "index.html", "Open daily social intelligence report"),
                _artifact(directory, f"social-intel-{report['date']}.md", "Download Markdown report"),
                _artifact(directory, f"social-intel-{report['date']}.json", "Download JSON report"),
            ],
            "note": (
                "Read-only local report. Import official platform or Metricool CSV/JSON exports "
                "into the private .clipops-social-intel/inbox folder. Public YouTube RSS reports "
                "new uploads only; it does not provide performance analytics. Nothing is published."
            ),
        }
        summary = (
            f"Daily intelligence report created: {report['post_count']} imported posts across "
            f"{report['platform_count']} platform/account group(s), and "
            f"{report['new_youtube_uploads']} recent public YouTube upload(s)."
        )
    elif tool == "local-ai":
        result = clipops_local_ai.check_status()
        if result.get("model_installed"):
            summary = f"Local Ollama is ready with {result['model']}."
        elif result.get("available"):
            summary = f"Ollama is running, but {result['model']} is not installed."
        else:
            summary = "Local Ollama is not running. Install Ollama and the configured Qwen model to enable private AI assistance."
    elif tool == "ai-creative":
        if not isinstance(project, dict):
            raise ValueError("AI creative assistance needs an open local project")
        result = clipops_local_ai.generate_clip_ideas(
            (project or {}).get("segments", []) or [],
            clip,
        )
        summary = (
            f"Local AI generated {len(result['hooks'])} hooks, {len(result['titles'])} titles and "
            f"{len(result['visual_beats'])} anchored visual ideas. Review before use."
        )
    elif tool == "storyboard":
        if not media_path:
            raise ValueError("Storyboard needs the original source file")
        source = (project or {}).get("source") or {}
        plan = clipops_beats.build_storyboard_plan(
            (project or {}).get("segments", []) or [],
            source_duration=source.get("duration"),
            clip=clip,
            source_name=str(source.get("name") or Path(media_path).name),
        )
        brand = (project or {}).get("brand") or {}
        safe_brand = {
            key: brand[key] for key in
            ("font", "accent", "text", "background", "speaker_colors")
            if key in brand
        } if isinstance(brand, dict) else {}
        render_settings = {
            "preset": preset_name,
            "profile": profile,
            "style": (project or {}).get("style"),
            "resolution": (project or {}).get("resolution"),
            "framing": (project or {}).get("framing"),
            "caption_style": options.get("caption_style", "bold_punch"),
            "brand": safe_brand,
        }
        # Hash the potentially multi-gigabyte source once, not once per beat.
        source_digest = cache_mod.hash_file(media_path)
        for beat in plan["beats"]:
            beat["render_cache_fingerprint"] = clipops_beats.beat_render_cache_key(
                media_path, beat, render_settings, source_sha256=source_digest
            )
            beat["render_cache_stage"] = "fingerprint_ready_not_rendered"
            beat["cache_dependencies"] = list(beat.get("transition_dependencies", []))
        base = _tool_dir(root, project)
        storyboard_root = base / "storyboards"
        storyboard_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if storyboard_root.is_symlink() or not storyboard_root.resolve().is_relative_to(base.resolve()):
            raise ValueError("Storyboard folder is not a safe project path")
        directory = storyboard_root / plan["plan_id"]
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.is_symlink() or not directory.resolve().is_relative_to(storyboard_root.resolve()):
            raise ValueError("Storyboard output folder is not a safe project path")
        preview = clipops_beats.write_storyboard(
            media_path, plan, directory, source_sha256=source_digest)
        result = {
            "plan_id": plan["plan_id"],
            "beat_count": preview["beat_count"],
            "frame_count": preview["frame_count"],
            "cached_frames": preview["cached_frames"],
            "preview_failures": preview["preview_failures"],
            "timeline_duration": plan["timeline_duration"],
            "human_approval_required": plan["human_approval_required"],
            "edits_applied": False,
            "final_video_rendered": False,
            "external_calls": 0,
            "artifacts": [
                _artifact(directory, "index.html", "Open storyboard review"),
                _artifact(directory, "storyboard.json", "Download storyboard manifest"),
            ],
            "note": (
                "Source stills and beat cache fingerprints only. No per-beat MP4 was rendered; "
                "final export continues through the existing FFmpeg render, QC and approval path."
            ),
        }
        summary = (
            f"Storyboard created for {preview['beat_count']} beat(s), "
            f"with {preview['frame_count']} local frame preview(s). Review required."
        )
    elif tool == "render-cache":
        if not media_path:
            raise ValueError("Render cache lookup needs the original source file")
        directory = _tool_dir(root, project) / "render-cache"
        cache = cache_mod.RenderCache(directory)
        key = cache_mod.scene_key([media_path], {
            "preset": preset_name, "profile": profile,
            "clip_id": (clip or {}).get("id"),
            "start": (clip or {}).get("start"), "end": (clip or {}).get("end"),
            "caption_style": options.get("caption_style", "bold_punch")})
        cached = cache.lookup(key)
        result = {"hit": bool(cached), "key": key[:16],
                  "cached_file": cached.name if cached else None,
                  "note": "Lookup only. A miss leaves the current renderer and output contract unchanged."}
        summary = ("Matching cached render found." if cached else
                   "No matching cached render; normal rendering remains unchanged.")
    elif tool == "update-check":
        repository = Path(__file__).resolve().parent
        fetch = options.get("fetch", True)
        if type(fetch) is not bool:
            raise ValueError("Update-check fetch must be true or false")
        result = update_mod.check_update(repository, fetch=fetch)
        summary = ("An update is available; the checker did not pull or merge anything."
                   if result["update_available"] else
                   "Update check complete; no fast-forward update is available.")
    elif tool == "config-logging":
        directory = _tool_dir(root, project)
        config = config_mod.load_config(Path(root) / "clipops.json")
        # One shared root log keeps the idempotent logger useful across projects.
        config_mod.setup_logging(Path(root) / "clipops.log", config.get("log_level", "INFO"))
        result = {"config": config, "logging": "enabled",
                  "log_file": "clipops.log", "secrets_exposed": False}
        summary = "Local configuration loaded and structured logging enabled; secret environment values are not shown."
    elif tool == "instruction-plan":
        # No silent default plan: empty instruction asks the user instead.
        result = instruction_mod.parse_instruction(options.get("instruction"))
        summary = (f"{len(result['operations'])} planned operation(s) — "
                   "review before anything runs.")
    elif tool in ("social-pack", "meta-pack", "loop-plan"):
        title = options.get("title") or (clip or {}).get("title") or \
            (project or {}).get("name", "Clip")
        text = " ".join(c["text"] for c in _cues(project, clip))
        duration = float(clip["end"] - clip["start"]) if clip else None
        topic = str(options.get("topic", ""))[:200]
        locale = str(options.get("locale", ""))[:80]
        if tool == "social-pack":
            result = social_mod.build_social_pack(
                title=title, transcript=text, topic=topic, locale=locale,
                duration_s=duration)
            metrics_csv = options.get("metrics_csv") or ""
            if metrics_csv:
                if not isinstance(metrics_csv, str) or len(metrics_csv) > 200_000:
                    raise ValueError("Metrics CSV must be text under 200 KB")
                rows, errors = social_mod.parse_metrics_csv(metrics_csv)
                result["learning_loop"] = social_mod.analyze_metrics(rows)
                result["learning_loop"]["parse_errors"] = errors
            summary = ("Social pack for 4 platforms (EN + Arabic copy, "
                       "safe-zone validation). Nothing was posted.")
        elif tool == "meta-pack":
            result = social_mod.build_meta_pack(
                title=title, transcript=text, topic=topic, locale=locale,
                duration_s=duration)
            summary = ("Meta pack: IG/FB variants, cross-post checklist, "
                       "dry-run manifest (approval gate closed). "
                       "Nothing was published.")
        else:
            cues = _cues(project, clip)
            if not cues:
                raise ValueError("Loop plan needs transcript cues for the clip")
            score = social_mod.loop_score(cues, duration_s=duration)
            try:
                point = social_mod.find_loop_point(cues)
            except ValueError:
                point = None
            crossfade = float(options.get("crossfade_s", 0.5))
            command = None
            if duration and duration >= 3:
                command = social_mod.loop_render_command(
                    "SOURCE", "loop-output.mp4", duration_s=duration,
                    crossfade_s=crossfade)
            result = {"score": score, "loop_point": point,
                      "crossfade_s": crossfade,
                      "render_command_plan": command, "rendered": False,
                      "note": "Plan only by default; set render_loop with a "
                              "rendered clip to write a loop file locally."}
            if options.get("render_loop"):
                if not media_path or not duration:
                    raise ValueError("Loop render needs a rendered clip file")
                directory = _tool_dir(root, project)
                out = directory / "loop-output.mp4"
                report = social_mod.render_loop(
                    media_path, out, duration_s=duration,
                    crossfade_s=crossfade)
                result["rendered"] = True
                result["render"] = {k: v for k, v in report.items()
                                    if k != "output"}
                result["artifact"] = _artifact(directory, out.name,
                                               "Download loop render")
            summary = (f"Loop score {score['loop_score']} (heuristic). "
                       + ("Loop file rendered locally."
                          if result["rendered"] else "Plan only."))
    return {"tool": tool, "summary": summary, "result": result,
            "seconds": round(time.perf_counter() - started, 4)}


def eta_for_project(project):
    """Honest ETA range from progress + estimator (round 3 #8)."""
    progress = project.get("progress")
    value = None
    if isinstance(progress, (int, float)):
        value = float(progress)
    elif isinstance(progress, dict) and progress.get("total"):
        value = 100 * float(progress.get("completed", progress.get("done", 0))) \
            / float(progress["total"])
    duration = float((project.get("source") or {}).get("duration") or 0)
    est = estimator.estimate(max(duration, 1), preset=_preset({}, project))
    total = est["estimated_render_seconds"]
    if value is None:
        return {"eta_seconds_range": [round(total * 0.5), round(total * 2)],
                "basis": "estimator only; stage progress not measured yet"}
    remaining = max(0.0, total * (1 - min(value, 100) / 100))
    return {"eta_seconds_range": [round(remaining * 0.5), round(remaining * 2)],
            "progress_percent": round(min(value, 100), 1),
            "basis": "measured progress × estimator; wide range on purpose"}
