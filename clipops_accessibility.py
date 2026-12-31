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


def to_srt(cues):
    blocks = [f"{i}\n{_stamp(c['start'])} --> {_stamp(c['end'])}\n{c['text']}"
              for i, c in enumerate(cues, 1)]
    return "\n\n".join(blocks) + "\n"


def to_vtt(cues):
    blocks = [f"{_stamp(c['start'], comma=False)} --> "
              f"{_stamp(c['end'], comma=False)}\n{_vtt_text(c['text'])}"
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
