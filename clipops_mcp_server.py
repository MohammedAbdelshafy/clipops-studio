"""Local stdio MCP bridge for ClipOps Studio.

The bridge exposes ClipOps' existing project and editorial primitives to MCP
clients. It never renders, approves, exports, uploads, or publishes. Mutating
tools require confirm=true and use ClipOps' project lock / optimistic timing
checks. All data stays on the configured local project root.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import logging
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

import clipops_presets
import clipops_scene_review
import clipops_skill_checks
import clipops_studio_tools as studio_tools
import clipops_creative_review as creative_review
import pilot
import pilot_intelligence
import clipops_history

LOG = logging.getLogger("clipops.mcp")
VERSION = "0.1.0"
SUPPORTED_PROTOCOLS = (
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
)
PROJECT_ID = re.compile(r"^[a-f0-9]{32}$")
MAX_TRANSCRIPT_SEGMENTS = 20000
MAX_SEARCH_QUERY = 200
MAX_SEARCH_RESULTS = 50


def _object(value: Any, name: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object")
    return value


def _project_id(value: Any) -> str:
    if not isinstance(value, str) or not PROJECT_ID.fullmatch(value):
        raise ValueError("project_id must be a 32-character ClipOps project ID")
    return value


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _json_safe(value: Any) -> Any:
    """Convert tool output to strict JSON values and discard non-finite floats."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _transcript_digest(segments: list[dict]) -> str:
    payload = json.dumps(segments, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _public_source(source: Any) -> dict:
    if not isinstance(source, dict):
        return {}
    return {key: source[key] for key in ("name", "duration", "dimensions")
            if key in source}


def _public_clip(clip: dict) -> dict:
    allowed = (
        "id", "start", "end", "score", "rationale", "title", "description",
        "cta", "preview", "review", "rendered", "selection_edited",
        "remove_ranges", "punch_ins",
    )
    result = {key: clip[key] for key in allowed if key in clip}
    qc = clip.get("qc")
    if isinstance(qc, dict):
        result["qc"] = {key: qc[key] for key in
                        ("passed", "checks", "manual_review", "dimensions")
                        if key in qc}
    render = clip.get("render")
    if isinstance(render, dict):
        result["render"] = {key: render[key] for key in
                            ("duration", "framing", "framing_reason", "dimensions",
                             "upscaled", "encoder", "encoder_requested", "warnings")
                            if key in render}
    return result


def _public_history_summary(summary: dict) -> dict:
    return {
        "project_id": summary.get("project_id"),
        "revision": summary.get("revision"),
        "undo_count": summary.get("undo_count", 0),
        "redo_count": summary.get("redo_count", 0),
        "latest_undo": summary.get("latest_undo"),
        "maximum_depth": summary.get("maximum_depth", 50),
        "storage": summary.get("storage", "private_compressed_local_project"),
        "media_included": summary.get("media_included", False),
        "maximum_history_bytes": summary.get("maximum_history_bytes", clipops_history.MAX_HISTORY_BYTES),
    }


def _public_project_summary(project: dict) -> dict:
    result = {key: project[key] for key in
              ("id", "name", "status", "stage", "progress", "updated_at",
               "created_at", "style", "platform", "audience")
              if key in project}
    result["source"] = _public_source(project.get("source"))
    candidates = project.get("candidates") or []
    result["candidate_count"] = len(candidates)
    result["rendered_count"] = sum(bool(item.get("rendered")) for item in candidates)
    result["approved_count"] = sum(item.get("review") == "approved" for item in candidates)
    return result


def _segment_view(segment: dict, *, include_words: bool) -> dict:
    row = {key: segment[key] for key in ("start", "end", "text", "speaker")
           if key in segment}
    words = segment.get("words") or []
    if include_words and words:
        row["words"] = [
            {key: word[key] for key in ("word", "text", "start", "end") if key in word}
            for word in words if isinstance(word, dict)
        ]
    return row


class ClipOpsMCPServer:
    """Project-scoped tool dispatcher; safe to test without starting stdio."""

    def __init__(self, root: str | Path, *, engine=pilot):
        self.engine = engine
        self.root = engine.private_root(root)

    def _project(self, project_id: Any) -> dict:
        return self.engine.get_project(self.root, _project_id(project_id))

    @staticmethod
    def _candidate(project: dict, candidate_id: Any) -> dict:
        if not isinstance(candidate_id, str) or not 1 <= len(candidate_id) <= 32:
            raise ValueError("candidate_id must identify an existing ClipOps candidate")
        clip = next((item for item in project.get("candidates", [])
                     if item.get("id") == candidate_id), None)
        if clip is None:
            raise ValueError("Candidate not found in this project")
        return clip

    def list_projects(self) -> dict:
        projects = self.engine.list_projects(self.root)
        return {"projects": [_public_project_summary(item) for item in projects],
                "count": len(projects), "storage": "local_only"}

    def get_timeline(self, arguments: dict) -> dict:
        project = self._project(arguments.get("project_id"))
        include_words = arguments.get("include_words", True)
        if type(include_words) is not bool:
            raise ValueError("include_words must be true or false")
        segments = project.get("segments") or []
        has_word_times = any(bool(row.get("words")) for row in segments)
        timeline_segments = [_segment_view(row, include_words=include_words)
                             for row in segments]
        result = {
            "project": _public_project_summary(project),
            "timeline_model": "source-relative candidate cut list",
            "source_duration": project.get("source", {}).get("duration"),
            "transcript_sha256": _transcript_digest(segments),
            "word_timing": "exact" if has_word_times else "cue_only",
            "segments": timeline_segments,
            "candidates": [_public_clip(item) for item in project.get("candidates", [])],
            "edits": project.get("edits", [])[-100:],
            "note": ("All timestamps are seconds relative to the original source. "
                     "This is ClipOps' current cut-list model, not a multi-track NLE timeline."),
        }
        return _json_safe(result)

    def search_transcript(self, arguments: dict) -> dict:
        project = self._project(arguments.get("project_id"))
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_SEARCH_QUERY:
            raise ValueError(f"query must contain 1 to {MAX_SEARCH_QUERY} characters")
        limit = arguments.get("limit", 20)
        if type(limit) is not int or not 1 <= limit <= MAX_SEARCH_RESULTS:
            raise ValueError(f"limit must be an integer from 1 to {MAX_SEARCH_RESULTS}")
        needle = query.strip().casefold()
        matches = []
        for index, segment in enumerate(project.get("segments", []) or []):
            text = str(segment.get("text", ""))
            if needle not in text.casefold():
                continue
            matches.append({
                "segment_index": index,
                "start": segment.get("start"),
                "end": segment.get("end"),
                "speaker": segment.get("speaker"),
                "text": text,
            })
            if len(matches) >= limit:
                break
        return {"query": query, "matches": matches, "count": len(matches),
                "method": "local_transcript_substring",
                "note": "Searches the stored transcript only; it does not inspect video frames."}

    def propose_cuts(self, arguments: dict) -> dict:
        project = self._project(arguments.get("project_id"))
        count = arguments.get("count", 8)
        audience = arguments.get("audience", project.get("audience", "general"))
        min_seconds = _finite_number(arguments.get("min_seconds", 12), "min_seconds")
        max_seconds = _finite_number(arguments.get("max_seconds", 55), "max_seconds")
        if type(count) is not int or not 1 <= count <= 24:
            raise ValueError("count must be an integer from 1 to 24")
        if audience not in pilot_intelligence.AUDIENCES:
            raise ValueError("Choose a supported ClipOps audience")
        if not 0 < min_seconds <= max_seconds <= 180:
            raise ValueError("Choose a valid duration range between 0 and 180 seconds")
        candidates = pilot_intelligence.rank_candidates(
            project.get("segments", []), limit=count, audience=audience,
            min_seconds=min_seconds, max_seconds=max_seconds)
        return {
            "candidates": _json_safe(candidates),
            "count": len(candidates),
            "method": "offline_transcript_heuristics",
            "source": "stored_timestamped_transcript",
            "note": "These are proposals, not edits. Verify context, accuracy, rights and audio before rendering.",
        }

    def inspect_candidate(self, arguments: dict) -> dict:
        project = self._project(arguments.get("project_id"))
        clip = self._candidate(project, arguments.get("candidate_id"))
        include_scenes = arguments.get("include_scene_detection", False)
        if type(include_scenes) is not bool:
            raise ValueError("include_scene_detection must be true or false")
        rows = creative_review.clean_segments(project.get("segments", []))
        review = creative_review.review_candidate(rows, clip)
        review["editorial_skill_review"] = clipops_skill_checks.review_skill_checks(
            rows, review, project.get("source", {}).get("duration"))
        result = {"candidate": _public_clip(clip), "editorial_review": review}
        if include_scenes:
            source = self.engine.get_media_path(
                self.root, project["id"], kind="source")
            result["scene_review"] = clipops_scene_review.scene_review(
                source, clip["start"], clip["end"])
        result["note"] = ("Inspection is read-only. Scene detection, when requested, "
                          "uses local FFmpeg and does not apply cuts.")
        return _json_safe(result)

    def preview_candidate_edit(self, arguments: dict) -> dict:
        """Build a read-only, source-bounded candidate edit proposal."""
        project = self._project(arguments.get("project_id"))
        clip = self._candidate(project, arguments.get("candidate_id"))
        instruction = arguments.get("instruction")
        proposal = creative_review.propose_edit(
            clip, instruction, project.get("source", {}).get("duration"))
        return {
            "candidate": _public_clip(clip),
            "proposal": proposal,
            "proposal_only": True,
            "note": ("Read-only preview. Nothing was changed. Review source audio and transcript "
                     "context; apply_candidate_edit requires explicit confirmation and current timing."),
        }

    def apply_candidate_edit(self, arguments: dict) -> dict:
        if arguments.get("confirm") is not True:
            raise ValueError("Set confirm=true only after reviewing the exact proposed candidate changes")
        project_id = _project_id(arguments.get("project_id"))
        project = self._project(project_id)
        clip = self._candidate(project, arguments.get("candidate_id"))
        expected_start = _finite_number(arguments.get("expected_start"), "expected_start")
        expected_end = _finite_number(arguments.get("expected_end"), "expected_end")
        if (round(expected_start, 3) != round(float(clip["start"]), 3)
                or round(expected_end, 3) != round(float(clip["end"]), 3)):
            raise ValueError("Candidate timing changed. Refresh get_timeline and review again.")
        allowed = {"start", "end", "title", "description", "cta", "editor",
                   "remove_ranges", "punch_ins"}
        updates = {key: arguments[key] for key in allowed if key in arguments}
        if not updates:
            raise ValueError("Supply at least one candidate field to change")
        # The underlying project engine checks exact current timing under its
        # project lock before writing, preventing a stale agent from overwriting
        # a newer human or agent edit.
        updates["candidate_id"] = clip["id"]
        updates["expected_timing"] = {
            "start": clip["start"], "end": clip["end"],
            "remove_ranges": clip.get("remove_ranges", []),
            "punch_ins": clip.get("punch_ins", []),
        }
        updated = self.engine.edit_project(self.root, project_id, **updates)
        studio_tools.schedule_project_autosave(self.root, updated)
        refreshed = self._candidate(updated, clip["id"])
        return {
            "candidate": _public_clip(refreshed),
            "approval_reset": True,
            "note": ("Candidate edit saved locally. Existing approval/render validity is reset "
                     "where ClipOps requires it; inspect and render again. Nothing was approved, "
                     "rendered, exported, uploaded or published."),
        }

    def apply_transcript_revision(self, arguments: dict) -> dict:
        if arguments.get("confirm") is not True:
            raise ValueError("Set confirm=true only after reviewing the full transcript revision")
        project_id = _project_id(arguments.get("project_id"))
        project = self._project(project_id)
        expected = arguments.get("expected_transcript_sha256")
        if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
            raise ValueError("expected_transcript_sha256 must be a SHA-256 digest from get_timeline")
        current = project.get("segments", []) or []
        actual = _transcript_digest(current)
        if not hmac.compare_digest(expected, actual):
            raise ValueError("Transcript changed since inspection. Refresh get_timeline before editing.")
        segments = arguments.get("segments")
        if not isinstance(segments, list) or not 1 <= len(segments) <= MAX_TRANSCRIPT_SEGMENTS:
            raise ValueError(f"segments must contain 1 to {MAX_TRANSCRIPT_SEGMENTS} timed cues")
        updated = self.engine.edit_project(
            self.root, project_id, segments=segments,
            expected_transcript_sha256=expected)
        studio_tools.schedule_project_autosave(self.root, updated)
        next_segments = updated.get("segments", []) or []
        return {
            "segment_count_before": len(current),
            "segment_count_after": len(next_segments),
            "transcript_sha256": _transcript_digest(next_segments),
            "approval_reset": True,
            "note": ("Transcript revision saved locally. Candidate selections and rendered approvals "
                     "may be invalidated; re-check caption timing against the original audio. "
                     "Nothing was rendered, approved, exported, uploaded or published."),
        }

    def create_project_version(self, arguments: dict) -> dict:
        if arguments.get("confirm") is not True:
            raise ValueError("Set confirm=true to create a separate project version")
        project_id = _project_id(arguments.get("project_id"))
        self._project(project_id)
        target_platform = arguments.get("target_platform")
        if target_platform is not None and target_platform not in clipops_presets.PRESETS:
            raise ValueError("target_platform must be one of the supported ClipOps export presets")
        source_directory = self.root / project_id
        # The same cross-process lease used by render/edit operations prevents
        # copying a project while its state or artifacts are being rewritten.
        with self.engine.lock(source_directory, ".worker"):
            copied = studio_tools.duplicate_project(self.root, self.engine, project_id)
        version_id = copied["id"]
        updated = (self.engine.edit_project(self.root, version_id, platform=target_platform)
                   if target_platform else self._project(version_id))
        studio_tools.schedule_project_autosave(self.root, updated)
        return {
            "version": _public_project_summary(updated),
            "source_project_id": project_id,
            "approvals_reset": True,
            "note": ("Created a separate local project copy. The original remains unchanged. "
                     "The copy has pending approvals; a platform change also invalidates old renders. "
                     "This is project duplication, not shared multi-timeline editing."),
        }

    def get_history(self, arguments: dict) -> dict:
        project_id = _project_id(arguments.get("project_id"))
        return _public_history_summary(clipops_history.summary(self.root, project_id))

    def restore_history(self, arguments: dict) -> dict:
        if arguments.get("confirm") is not True:
            raise ValueError("Set confirm=true only after inspecting the current history and project revision")
        project_id = _project_id(arguments.get("project_id"))
        direction = arguments.get("direction")
        if direction not in ("undo", "redo"):
            raise ValueError("direction must be undo or redo")
        expected_revision = arguments.get("expected_revision")
        result = clipops_history.restore(
            self.root, project_id, direction, expected_revision=expected_revision)
        updated = result.pop("project")
        studio_tools.schedule_project_autosave(self.root, updated)
        return result

    def call_tool(self, name: str, arguments: Any) -> dict:
        args = _object(arguments, "arguments")
        methods = {
            "list_projects": lambda _args: self.list_projects(),
            "get_timeline": self.get_timeline,
            "search_transcript": self.search_transcript,
            "propose_cuts": self.propose_cuts,
            "inspect_candidate": self.inspect_candidate,
            "preview_candidate_edit": self.preview_candidate_edit,
            "apply_candidate_edit": self.apply_candidate_edit,
            "apply_transcript_revision": self.apply_transcript_revision,
            "create_project_version": self.create_project_version,
            "get_edit_history": self.get_history,
            "restore_edit_history": self.restore_history,
        }
        method = methods.get(name)
        if method is None:
            raise ValueError(f"Unknown ClipOps tool: {name}")
        return _json_safe(method(args))


TOOL_DEFINITIONS = [
    {
        "name": "list_projects",
        "description": "List local ClipOps projects with private source paths and file hashes omitted.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "get_timeline",
        "description": "Inspect source-relative transcript cues, word timings, candidate cuts, edit history and approvals. Does not change the project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "include_words": {"type": "boolean", "default": True},
            },
            "required": ["project_id"], "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "search_transcript",
        "description": "Search the local timed transcript and return matching source timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "query": {"type": "string", "minLength": 1, "maxLength": MAX_SEARCH_QUERY},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_SEARCH_RESULTS, "default": 20},
            },
            "required": ["project_id", "query"], "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "propose_cuts",
        "description": "Generate offline transcript-based clip proposals. It never creates or applies a candidate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "count": {"type": "integer", "minimum": 1, "maximum": 24, "default": 8},
                "audience": {"type": "string"},
                "min_seconds": {"type": "number", "exclusiveMinimum": 0, "maximum": 180, "default": 12},
                "max_seconds": {"type": "number", "exclusiveMinimum": 0, "maximum": 180, "default": 55},
            },
            "required": ["project_id"], "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "inspect_candidate",
        "description": "Run local source-grounded editorial checks on one candidate; optional scene-change analysis is read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "candidate_id": {"type": "string", "minLength": 1, "maxLength": 32},
                "include_scene_detection": {"type": "boolean", "default": False},
            },
            "required": ["project_id", "candidate_id"], "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "preview_candidate_edit",
        "description": "Preview a bounded candidate edit instruction without mutating the project. Use this first; inspect the proposal and source context, then call apply_candidate_edit with explicit confirmation and current timing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "candidate_id": {"type": "string", "minLength": 1, "maxLength": 32},
                "instruction": {"type": "string", "minLength": 1, "maxLength": 1000}
            },
            "required": ["project_id", "candidate_id", "instruction"],
            "additionalProperties": False
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "candidate": {"type": "object"},
                "proposal": {"type": "object"},
                "proposal_only": {"type": "boolean", "const": True},
                "note": {"type": "string"}
            },
            "required": ["candidate", "proposal", "proposal_only", "note"],
            "additionalProperties": False
        },
        "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}
    },
    {
        "name": "apply_candidate_edit",
        "description": "Apply reviewed metadata or source-time cut changes to one candidate. Requires confirm=true and the current expected start/end from get_timeline. Approval is reset as required; never renders or publishes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "candidate_id": {"type": "string", "minLength": 1, "maxLength": 32},
                "expected_start": {"type": "number"},
                "expected_end": {"type": "number"},
                "confirm": {"type": "boolean"},
                "start": {"type": "number"},
                "end": {"type": "number"},
                "title": {"type": "string", "maxLength": 240},
                "description": {"type": "string", "maxLength": 2000},
                "cta": {"type": "string", "maxLength": 500},
                "editor": {"type": "string", "maxLength": 100},
                "remove_ranges": {"type": "array", "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number"}}},
                "punch_ins": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["project_id", "candidate_id", "expected_start", "expected_end", "confirm"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
    },
    {
        "name": "apply_transcript_revision",
        "description": "Replace a project's timed transcript after explicit confirmation and a matching SHA-256 revision token. Candidate selections and approvals may be invalidated. Re-check every cue against audio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "expected_transcript_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "segments": {
                    "type": "array", "minItems": 1, "maxItems": MAX_TRANSCRIPT_SEGMENTS,
                    "items": {
                        "type": "object",
                        "required": ["start", "end", "text"],
                        "properties": {
                            "start": {"type": "number"},
                            "end": {"type": "number"},
                            "text": {"type": "string"},
                            "speaker": {"type": "string"},
                            "words": {"type": "array"},
                        },
                    },
                },
                "confirm": {"type": "boolean"},
            },
            "required": ["project_id", "expected_transcript_sha256", "segments", "confirm"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
    },
    {
        "name": "get_edit_history",
        "description": "Inspect local project undo/redo counts and a revision token. Read-only; does not change the project.",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"}},
            "required": ["project_id"], "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "revision": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "undo_count": {"type": "integer", "minimum": 0},
                "redo_count": {"type": "integer", "minimum": 0},
                "latest_undo": {
                    "anyOf": [
                        {"type": "object", "properties": {
                            "revision": {"type": "string"},
                            "at": {"type": "string"},
                            "candidate": {"type": ["string", "null"]},
                            "fields": {"type": "array", "items": {"type": "string"}}
                        }, "required": ["revision", "at", "candidate", "fields"], "additionalProperties": False},
                        {"type": "null"}
                    ]
                },
                "maximum_depth": {"type": "integer"},
                "storage": {"type": "string"},
                "media_included": {"type": "boolean"},
                "maximum_history_bytes": {"type": "integer"}
            },
            "required": ["project_id", "revision", "undo_count", "redo_count", "latest_undo",
                         "maximum_depth", "storage", "media_included", "maximum_history_bytes"],
            "additionalProperties": False
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "restore_edit_history",
        "description": "Undo or redo one editorial project revision. Requires explicit confirmation and the exact current revision returned by get_edit_history. Every restored render, QC, caption review and approval is invalidated.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "direction": {"type": "string", "enum": ["undo", "redo"]},
                "expected_revision": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "confirm": {"type": "boolean"},
            },
            "required": ["project_id", "direction", "expected_revision", "confirm"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "direction": {"type": "string", "enum": ["undo", "redo"]},
                "undo_count": {"type": "integer", "minimum": 0},
                "redo_count": {"type": "integer", "minimum": 0},
                "revision": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                "invalidated_render_count": {"type": "integer", "minimum": 0},
                "note": {"type": "string"}
            },
            "required": ["direction", "undo_count", "redo_count", "revision",
                         "invalidated_render_count", "note"],
            "additionalProperties": False
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True,
                        "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "create_project_version",
        "description": "Create a separate local project copy for another format or editorial version. The original stays unchanged and all approvals reset to pending.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
                "target_platform": {"type": "string", "enum": list(clipops_presets.PRESETS)},
                "confirm": {"type": "boolean"},
            },
            "required": ["project_id", "confirm"], "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
]


def _tool_error(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def handle_message(server: ClipOpsMCPServer, message: Any) -> dict | None:
    """Handle one newline-delimited JSON-RPC message."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": message.get("id") if isinstance(message, dict) else None,
                "error": {"code": -32600, "message": "Invalid JSON-RPC request"}}
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params") or {}
    if request_id is None:
        # Notifications (including notifications/initialized) have no response.
        return None
    if method == "initialize":
        requested = params.get("protocolVersion") if isinstance(params, dict) else None
        version = requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        result = {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "clipops-studio", "version": VERSION},
            "instructions": ("Local-only ClipOps tools. Mutating calls require explicit confirmation. "
                             "The bridge never renders, approves, exports, uploads or publishes."),
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOL_DEFINITIONS}
    elif method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return {"jsonrpc": "2.0", "id": request_id,
                    "error": {"code": -32602, "message": "tools/call requires a tool name"}}
        try:
            output = server.call_tool(params["name"], params.get("arguments", {}))
            result = {"content": [{"type": "text",
                                   "text": json.dumps(output, ensure_ascii=False,
                                                      allow_nan=False)}],
                      "structuredContent": output}
        except (ValueError, FileNotFoundError, PermissionError, KeyError) as exc:
            result = _tool_error(str(exc))
        except Exception:
            LOG.exception("ClipOps MCP tool failed")
            result = _tool_error("ClipOps operation failed. Check the local ClipOps log.")
    else:
        return {"jsonrpc": "2.0", "id": request_id,
                "error": {"code": -32601, "message": "Method not found"}}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve_stdio(server: ClipOpsMCPServer, *, stdin=None, stdout=None) -> None:
    """Serve MCP JSON-RPC over stdio; stdout is reserved for protocol messages."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        if not line.strip():
            continue
        if len(line.encode("utf-8", errors="replace")) > 8 * 1024 * 1024:
            response = {"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": "Message too large"}}
        else:
            try:
                request = json.loads(line)
            except json.JSONDecodeError:
                response = {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32700, "message": "Parse error"}}
            else:
                response = handle_message(server, request)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False) + "\n")
            stdout.flush()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Expose local ClipOps projects to MCP-compatible coding agents")
    parser.add_argument("--root", default=os.environ.get("CLIPOPS_ROOT"),
                        help="private ClipOps project root (or set CLIPOPS_ROOT)")
    args = parser.parse_args(argv)
    if not args.root:
        parser.error("provide --root or set CLIPOPS_ROOT")
    logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        server = ClipOpsMCPServer(args.root)
    except Exception as exc:
        parser.error(f"cannot open private project root: {exc}")
    serve_stdio(server)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
