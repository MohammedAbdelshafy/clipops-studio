"""Accessibility pack (round 2 #18): SRT/VTT sidecars + transcript + QC.

Sidecar captions viewers can toggle, a readable transcript document, and
the round-1 caption QC report (incl. contrast) in one pack.
"""
from __future__ import annotations

from pathlib import Path
import time

from clipops_caption_qc import check_captions


def _stamp(seconds, *, comma=True):
    # Round via total milliseconds so 59.9996s becomes 00:01:00,000,
    # never the invalid 00:00:59,1000.
    total_ms = int(round(max(0.0, float(seconds)) * 1000))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    sep = "," if comma else "."
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _vtt_text(text):
    """Escape WebVTT cue payload: &, <, > and the --> timing separator."""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace("-->", "--&gt;"))


def _clean(text):
    """Collapse blank lines so transcript text cannot inject fake cues."""
    lines = [ln.strip() for ln in str(text).replace("\r", "\n").split("\n")]
    return "\n".join(ln for ln in lines if ln).replace("-->", "-- >")


def validate_cues(cues):
    """Shared exporter normalisation.

    Hard-fails only on unusable cues (non-finite, negative, end<=start,
    empty text). Overlapping or unsorted cues — routine in ASR output and
    after clip clamping — are sorted and clamped instead of failing the
    whole export: a cue starting inside the previous cue is shifted to
    the previous end, keeping its text and at least 0.1s duration.
    Returns normalised copies; inputs are not mutated.
    """
    import math
    rows = []
    for i, c in enumerate(cues):
        start, end = float(c["start"]), float(c["end"])
        if not (math.isfinite(start) and math.isfinite(end)) or start < 0 or end <= start:
            raise ValueError(f"cue {i}: need finite 0 <= start < end")
        if not str(c.get("text", "")).strip():
            raise ValueError(f"cue {i}: empty text")
        rows.append({**c, "start": start, "end": end})
    rows.sort(key=lambda c: (c["start"], c["end"]))
    prev_end = None
    for row in rows:
        if prev_end is not None and row["start"] < prev_end:
            row["start"] = prev_end
            if row["end"] <= row["start"]:
                row["end"] = row["start"] + 0.1
        prev_end = row["end"]
    return rows


def to_srt(cues):
    cues = validate_cues(cues)
    blocks = [f"{i}\n{_stamp(c['start'])} --> {_stamp(c['end'])}\n{_clean(c['text'])}"
              for i, c in enumerate(cues, 1)]
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def to_vtt(cues):
    cues = validate_cues(cues)
    blocks = [f"{_stamp(c['start'], comma=False)} --> "
              f"{_stamp(c['end'], comma=False)}\n{_vtt_text(_clean(c['text']))}"
              for c in cues]
    return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n"


def transcript_doc(cues, *, title="Transcript"):
    lines = [f"# {title}", ""]
    for c in cues:
        lines.append(f"[{_stamp(c['start'], comma=False)[:8]}] {c['text']}")
    return "\n".join(lines) + "\n"


def build_accessibility_pack(cues, out_dir, *, title="Transcript",
                             text_color="#FFFFFF", background_color="#000000"):
    started = time.perf_counter()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {"captions.srt": to_srt(cues), "captions.vtt": to_vtt(cues),
             "transcript.md": transcript_doc(cues, title=title)}
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")
    qc = check_captions(cues, text_color=text_color,
                        background_color=background_color)
    return {"written": sorted(files), "caption_qc": qc,
            "seconds": round(time.perf_counter() - started, 6)}
