"""Server-side, per-cue review evidence for the local ClipOps pilot.

Integration contract:
* Derive ``source_method`` from stored project state, never from an edit request.
* Keep review records in server-owned project state, separate from transcript rows.
  Add a record only in response to a deliberate individual review action with a
  named reviewer; never accept a client's ``reviewed`` flag or list of records.
* Before approving an exact render, call ``pending`` with the current transcript,
  the clip's retained *source-time* ranges and those stored records. Reject
  approval while the returned list is nonempty. The normal render/hash/rights
  approval remains a separate mandatory gate.

Records bind the row index, full cue data and source method. Inserting, reordering
or editing cues invalidates affected records, including speaker/word-time edits.
All cues remain flagged until server-owned provenance is available: recognizer
confidence and imported text do not prove that the caption matches the audio.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import unicodedata


def _method(source_method):
    return source_method.strip().lower() if isinstance(source_method, str) else ""


def _interval(start, end):
    if isinstance(start, bool) or isinstance(end, bool):
        raise ValueError("Caption times must be finite numbers")
    try:
        a, b = float(start), float(end)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Caption times must be finite numbers") from exc
    if not math.isfinite(a) or not math.isfinite(b) or not 0 <= a < b:
        raise ValueError("Caption interval is invalid")
    return a, b


def _cue(segments, index):
    if not isinstance(segments, list) or type(index) is not int or not 0 <= index < len(segments):
        raise ValueError("Unknown caption cue")
    cue = segments[index]
    if not isinstance(cue, dict) or not isinstance(cue.get("text"), str) or not cue["text"].strip():
        raise ValueError("Invalid caption cue")
    _interval(cue.get("start"), cue.get("end"))
    if "words" in cue and (not isinstance(cue["words"], list) or
                           any(not isinstance(word, dict) for word in cue["words"])):
        raise ValueError("Invalid caption words")
    return cue


def _arabic(text):
    # Arabic script extends beyond the main U+0600 block, including presentation
    # forms and mathematical letters. Combining marks do not establish language.
    return any("ARABIC" in unicodedata.name(char, "") and unicodedata.category(char).startswith("L")
               for char in text)


def reasons(cue, source_method):
    """Return conservative review reasons, never an assertion of correctness."""
    if not isinstance(cue, dict) or not isinstance(cue.get("text"), str):
        raise ValueError("Invalid caption cue")
    flags = []
    if _arabic(cue["text"]):
        flags.append("arabic")
    method = _method(source_method)
    flags.append({"local asr": "unverified_asr", "imported": "unverified_import"}
                 .get(method, "unverified_source"))
    items = [cue] + (cue.get("words") if isinstance(cue.get("words"), list) else [])
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid caption words")
        if (item.get("uncertain") or item.get("review_required") or item.get("review_flags")
                or item.get("flags") or any(k in item for k in ("confidence", "probability"))):
            flags.append("uncertain_evidence")
            break
    return flags


def cue_key(segments, index, source_method):
    """Fingerprint the exact cue and its position within this transcript."""
    cue = _cue(segments, index)
    try:
        payload = json.dumps({"index": index, "cue": cue, "source_method": _method(source_method)},
                             ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("Caption cue must contain valid JSON") from exc
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_review(segments, index, reviewer, source_method):
    """Create evidence after an explicit server-handled action for this one cue."""
    cue = _cue(segments, index)
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer.strip()) > 100:
        raise ValueError("A named caption reviewer is required")
    if any(unicodedata.category(char).startswith("C") for char in reviewer):
        raise ValueError("Invalid caption reviewer")
    flags = reasons(cue, source_method)
    if not flags:
        raise ValueError("This cue is not flagged for individual review")
    return {"cue_key": cue_key(segments, index, source_method), "reviewer": reviewer.strip(),
            "at": datetime.now(timezone.utc).isoformat(), "reasons": flags}


def pending(segments, retained_ranges, records, source_method):
    """Return flagged, unreviewed cues intersecting any retained source range."""
    if not isinstance(segments, list) or not isinstance(retained_ranges, (list, tuple)) or not retained_ranges:
        raise ValueError("A transcript and retained source ranges are required")
    if not isinstance(records, list):
        raise ValueError("Caption review evidence must be a list")
    ranges = []
    for item in retained_ranges:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValueError("Invalid retained source range")
        a, b = _interval(*item)
        if ranges and a < ranges[-1][1]:
            raise ValueError("Retained source ranges must be ordered and disjoint")
        ranges.append((a, b))
    reviewed = {record["cue_key"] for record in records
                if isinstance(record, dict) and isinstance(record.get("cue_key"), str)
                and isinstance(record.get("reviewer"), str) and record["reviewer"].strip()
                and isinstance(record.get("at"), str) and record["at"].strip()}
    result = []
    for index in range(len(segments)):
        cue = _cue(segments, index)
        a, b = _interval(cue["start"], cue["end"])
        if not any(a < right and b > left for left, right in ranges):
            continue
        flags = reasons(cue, source_method)
        if flags:
            key = cue_key(segments, index, source_method)
            if key not in reviewed:
                result.append({"index": index, "cue_key": key, "start": a, "end": b, "reasons": flags})
    return result
