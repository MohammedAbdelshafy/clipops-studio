#!/usr/bin/env python3
"""Astra 6.3 offline workflow to rank and evidence-check ClipOps candidates.

Reads one existing local ClipOps project and its immutable timed transcript.
It proposes review priorities only: it never edits, renders, approves, uploads,
publishes, performs network calls, or sends media to a model provider.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path

from clipops_creative_review import (
    MAX_CANDIDATES, MAX_TRANSCRIPT_BYTES, TRANSCRIPT, clean_segments, review_candidate,
)
from clipops_moments import propose_clips
from clipops_skill_checks import review_skill_checks


class AstraClipOpsError(ValueError):
    """Invalid or incomplete ClipOps project input."""


def _read_project(project_dir):
    requested_root = Path(project_dir).expanduser()
    if requested_root.is_symlink():
        raise AstraClipOpsError("Linked project folders are not accepted")
    root = requested_root.resolve(strict=True)
    if not root.is_dir():
        raise AstraClipOpsError("Select an existing ClipOps project folder")
    state_path = root / "project.json"
    if state_path.is_symlink() or not state_path.is_file() or state_path.stat().st_size > 4 * 1024 * 1024:
        raise AstraClipOpsError("Project state is missing, linked or oversized")
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AstraClipOpsError("Project state is not valid JSON") from exc
    if not isinstance(state, dict):
        raise AstraClipOpsError("Project state must be a JSON object")

    name = state.get("transcript_file")
    if not isinstance(name, str) or not TRANSCRIPT.fullmatch(name):
        raise AstraClipOpsError("This workflow requires an immutable timed transcript; use the separate visual-only review lane for transcript-free projects")
    transcript = root / name
    if transcript.is_symlink() or not transcript.is_file() or transcript.stat().st_size > MAX_TRANSCRIPT_BYTES:
        raise AstraClipOpsError("Immutable transcript is missing, linked or oversized")
    try:
        rows = clean_segments(json.loads(transcript.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        raise AstraClipOpsError("Transcript is invalid JSON or invalid timed cue data") from exc

    source = state.get("source") or {}
    if not isinstance(source, dict):
        raise AstraClipOpsError("Project source metadata is invalid")
    duration = source.get("duration")
    if isinstance(duration, bool) or not isinstance(duration, (int, float)):
        raise AstraClipOpsError("A finite positive source duration is required")
    try:
        duration = float(duration)
    except (OverflowError, ValueError):
        raise AstraClipOpsError("A finite positive source duration is required") from None
    if not math.isfinite(duration) or duration <= 0:
        raise AstraClipOpsError("A finite positive source duration is required")
    if any(row["end"] > duration + .001 for row in rows):
        raise AstraClipOpsError("A transcript cue extends beyond the recorded source duration")

    if not rows:
        raise AstraClipOpsError("No timed transcript cues are present; use the separate visual-only review lane for transcript-free projects")
    candidates = state.get("candidates", [])
    if not isinstance(candidates, list) or len(candidates) > MAX_CANDIDATES:
        raise AstraClipOpsError("Invalid candidate list")
    return root, state, rows, float(duration), candidates


def _valid_candidate(clip, duration):
    if not isinstance(clip, dict):
        return False
    start, end = clip.get("start"), clip.get("end")
    if isinstance(start, bool) or isinstance(end, bool):
        return False
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
        return False
    try:
        start, end = float(start), float(end)
    except (OverflowError, ValueError):
        return False
    return math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration and .25 <= end-start <= 180


def _overlap_duplicate(clip, existing):
    start, end = clip["start"], clip["end"]
    for other in existing:
        if not _valid_candidate(other, float("inf")):
            continue
        overlap = max(0.0, min(end, other["end"]) - max(start, other["start"]))
        shortest = min(end-start, other["end"]-other["start"])
        if shortest > 0 and overlap / shortest > .60:
            return True
    return False


def _sortable_score(value):
    if isinstance(value, bool):
        return 0.0
    try:
        score = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return score if math.isfinite(score) else 0.0


def build_review(project_dir, *, generated_count=5):
    """Build a ranked, local-only evidence report without mutating project files."""
    if type(generated_count) is not int or not 0 <= generated_count <= 8:
        raise AstraClipOpsError("generated_count must be an integer from 0 to 8")
    root, state, rows, duration, existing = _read_project(project_dir)
    valid_existing = []
    invalid_existing = []
    for clip in existing:
        if _valid_candidate(clip, duration):
            valid_existing.append(clip)
        else:
            invalid_existing.append(str(clip.get("id", "unknown")) if isinstance(clip, dict) else "invalid")

    proposals = []
    proposal_note = None
    if generated_count and rows:
        # Bound the existing neighboring-window heuristic on large transcripts.
        if len(rows) > 20000:
            proposal_note = f"Heuristic proposals skipped: transcript has {len(rows)} cues; use stored candidates or a smaller transcript segment."
        else:
            try:
                output = propose_clips(rows, count=generated_count, min_seconds=15, max_seconds=60)
            except (ValueError, TypeError, KeyError) as exc:
                raise AstraClipOpsError(f"Offline moment proposal failed validation: {exc}") from exc
            for index, item in enumerate(output.get("clips", []), start=1):
                candidate = {
                    "id": f"astra-h{index:02d}", "start": item.get("start"),
                    "end": item.get("end"), "score": item.get("score"),
                    "title": "Offline transcript window proposal",
                }
                if _valid_candidate(candidate, duration) and not _overlap_duplicate(candidate, valid_existing + proposals):
                    proposals.append(candidate)

    selected = (valid_existing + proposals)[:MAX_CANDIDATES]
    reviewed = []
    for clip in selected:
        evidence = review_candidate(rows, clip, max_quotes=8)
        checks = review_skill_checks(rows, evidence, source_duration=duration)
        statuses = [item["status"] for item in checks["checks"]]
        verified = statuses.count("verified")
        needs_review = statuses.count("needs_review")
        unverified = len(statuses) - verified
        # This is evidence coverage only, not virality, editorial quality, or an approval.
        coverage = round(100 * verified / len(statuses), 1) if statuses else 0.0
        origin = "existing_ranked_candidate" if clip in valid_existing else "offline_window_heuristic"
        reviewed.append({
            "candidate_id": evidence.get("candidate_id"),
            "origin": origin,
            "source_range": evidence["source_range"],
            "original_or_heuristic_score": clip.get("score"),
            "evidence_coverage_percent": coverage,
            "verified_check_count": verified,
            "unverified_check_count": unverified,
            "needs_review_check_count": needs_review,
            "structural_warnings": evidence["warnings"],
            "hook_source": evidence["hook_source"],
            "verbatim_quote_bank": evidence["quote_bank"],
            "possible_profanity_terms": evidence["possible_profanity"],
            "checks": checks["checks"],
            "required_human_checks": [
                "Watch the full candidate and verify context, payoff and complete meaning.",
                "Listen against the original audio; verify Arabic dialect, code-switching and every caption.",
                "Check framing, speaker identity, audio, pacing, brand, platform safe areas and export quality.",
                "Confirm source ownership, consent and third-party rights.",
            ],
            "requires_human_review": True,
            "clip_approved": False,
            "render_requested": False,
            "publish_requested": False,
        })

    reviewed.sort(key=lambda item: (
        -item["verified_check_count"],
        item["unverified_check_count"],
        item["needs_review_check_count"],
        -_sortable_score(item["original_or_heuristic_score"]),
        item["source_range"][0],
    ))
    for rank, item in enumerate(reviewed, start=1):
        item["review_priority_rank"] = rank

    return {
        "schema_version": "1.0",
        "engine": "astra-6.3-clipops-review",
        "project_id": state.get("id"),
        "source_duration_seconds": duration,
        "analysis_method": "offline transcript evidence + existing ClipOps review checks + optional heuristic windows",
        "candidate_count": len(reviewed),
        "invalid_existing_candidate_ids": invalid_existing,
        "heuristic_proposal_note": proposal_note,
        "candidates": reviewed,
        "decision": "HUMAN_REVIEW_REQUIRED" if reviewed else "NO_REVIEWABLE_CANDIDATES",
        "interpretation": {
            "evidence_coverage_percent": "Share of structural checks that could be verified from project metadata and timed transcript only.",
            "score_limit": "The offline heuristic score is not a view prediction, virality probability, editorial acceptance score or business outcome.",
            "not_verified": "Visual context, sound quality, speaker identity, factual claims, story completeness, consent, rights and platform presentation require a human to inspect the original media.",
        },
        "guardrails": {
            "project_files_modified": False, "source_media_read_or_uploaded": False,
            "network_calls": False, "model_calls": False, "clip_edited": False,
            "rendered": False, "approval_granted": False, "published": False,
            "human_review_required": True,
        },
    }


def render_markdown(report):
    lines = [
        "# Astra 6.3 — ClipOps editorial review",
        "",
        f"**Decision: {report['decision']}**",
        "",
        f"- Project: {report['project_id'] or 'not named'}",
        f"- Source duration: {report['source_duration_seconds']:.2f}s",
        f"- Candidates reviewed: {report['candidate_count']}",
        f"- Invalid stored candidates excluded: {len(report['invalid_existing_candidate_ids'])}",
        f"- Heuristic proposal note: {report['heuristic_proposal_note'] or 'none'}",
        "",
        "This report is offline and advisory. It does not establish virality, approve an edit, or replace listening and watching the source.",
        "",
    ]
    for item in report["candidates"]:
        a, b = item["source_range"]
        lines += [
            f"## {item['review_priority_rank']}. {item['candidate_id']} ({a:.2f}s–{b:.2f}s)",
            "",
            f"- Origin: {item['origin']}",
            f"- Structural evidence coverage: {item['evidence_coverage_percent']:.1f}%",
            f"- Checks verified / unresolved / flagged for review: {item['verified_check_count']} / {item['unverified_check_count']} / {item['needs_review_check_count']}",
            f"- Heuristic/source score: {item['original_or_heuristic_score']}",
            "- Status: HUMAN REVIEW REQUIRED; not approved, rendered or published.",
            "",
        ]
        for check in item["checks"]:
            lines.append(f"- {check['status']}: {check['label']} — {check['detail']}")
        if item["hook_source"]:
            lines += ["", "Grounded hook excerpt:", "", f"> {item['hook_source']['verbatim']}", ""]
        if item["structural_warnings"]:
            lines += ["Warnings:", ""]
            lines.extend(f"- {warning}" for warning in item["structural_warnings"])
        lines.append("")
    lines += [
        "## Required human review",
        "",
        "- Watch the full source range for meaning, hook, payoff, context and ethical/brand fit.",
        "- Listen to the audio and verify captions, especially Arabic dialect and mixed-language segments.",
        "- Inspect visual framing, sound, pace, platform safe areas and the final render.",
        "- Confirm source rights, consent and any required approvals.",
        "",
        "No project data was changed. No media was uploaded. No render, approval or publication was triggered.",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", help="Existing private ClipOps project folder")
    parser.add_argument("--generated-count", type=int, default=5, help="New heuristic proposals to add (0–8)")
    parser.add_argument("--out", required=True, help="New output directory outside the project folder")
    args = parser.parse_args(argv)
    try:
        requested_project = Path(args.project_dir).expanduser()
        if requested_project.is_symlink():
            raise AstraClipOpsError("Linked project folders are not accepted")
        project = requested_project.resolve(strict=True)
        requested_out = Path(args.out).expanduser()
        if requested_out.is_symlink():
            raise AstraClipOpsError("Report output cannot be a linked directory")
        out = requested_out.resolve()
        if out == project or project in out.parents:
            raise AstraClipOpsError("Report output must be outside the project folder")
        if out.exists() and (not out.is_dir() or any(out.iterdir())):
            raise AstraClipOpsError("Output directory must be new or empty; refusing to overwrite")
        report = build_review(project, generated_count=args.generated_count)
        out.mkdir(parents=True, exist_ok=True)
        (out / "astra_clipops_review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "astra_clipops_review.md").write_text(render_markdown(report), encoding="utf-8")
        print(json.dumps({"decision": report["decision"], "candidate_count": report["candidate_count"],
                          "output": str(out)}, indent=2))
        return 0
    except (AstraClipOpsError, OSError) as exc:
        parser.exit(2, f"astra-clipops-review: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
