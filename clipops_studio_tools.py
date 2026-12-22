"""Round-3 studio tools service: wires round-1/2 modules to the UI/API.

Pure-ish dispatch layer so studio.py stays thin and every tool is testable
without HTTP. Errors are mapped to client-understandable payloads
(what happened / what to do / what was saved); stack traces never leave
the server (studio.py logs them).
"""
from __future__ import annotations

import json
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

TOOLS = ("health", "presets", "caption-qc", "hooks", "tighten", "audio-qc",
         "thumbnails", "posting", "moments", "broll", "bilingual",
         "accessibility", "estimator", "templates", "queue",
         "delivery-pack")
PRESET_NAMES = tuple(presets.PRESETS)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- client-understandable errors (round 3 #5) ---------------------------
_FIXES = [
    (r"ffmpeg|ffprobe", "Install ffmpeg (macOS: brew install ffmpeg), then run Health check."),
    (r"not found|no such|unavailable|missing", "Refresh the project list; if it persists, re-import the footage."),
    (r"busy|already.*running|queue is full", "Wait for the current job to finish, then try again."),
    (r"disk|space|storage", "Free disk space, then retry. Nothing was overwritten."),
    (r"permission|rights|approval", "Confirm editorial review and media rights for this clip first."),
    (r"unknown|invalid|choose|provide|expected", "Check the highlighted fields and try again."),
    (r"font", "Run Health check; it names a working caption font or the install fix."),
]


def friendly_error(exc, *, saved="Your project and previous exports were not changed."):
    message = str(exc).splitlines()[0][:300] if str(exc).strip() else "Something went wrong."
    # Never leak local paths to the UI.
    message = re.sub(r"(/[\w.\-]+)+", "[local file]", message)
    fix = next((f for pattern, f in _FIXES if re.search(pattern, message, re.I)),
               "Try again; if it repeats, run Health check and share its report.")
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
        self.path.write_text(json.dumps(sorted(ids)), encoding="utf8")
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
    rows = project.get("segments", []) or []
    if clip:
        rows = [r for r in rows if float(r["end"]) > clip["start"]
                and float(r["start"]) < clip["end"]]
    return [{"start": float(r["start"]), "end": float(r["end"]),
             "text": str(r.get("text", ""))} for r in rows]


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
        result = {"rtl": bilingual.check_rtl(cues),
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
