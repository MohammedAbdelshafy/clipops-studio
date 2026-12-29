"""Accessibility pack (round 2 #18): SRT/VTT sidecars + transcript + QC.

Sidecar captions viewers can toggle, a readable transcript document, and
the round-1 caption QC report (incl. contrast) in one pack.
"""
from __future__ import annotations

from pathlib import Path
import time

from clipops_caption_qc import check_captions


def _stamp(seconds, *, comma=True):
    seconds = max(0.0, float(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    sep = "," if comma else "."
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}{sep}{int(round((s % 1) * 1000)):03d}"


def to_srt(cues):
    blocks = [f"{i}\n{_stamp(c['start'])} --> {_stamp(c['end'])}\n{c['text']}"
              for i, c in enumerate(cues, 1)]
    return "\n\n".join(blocks) + "\n"


def to_vtt(cues):
    blocks = [f"{_stamp(c['start'], comma=False)} --> "
              f"{_stamp(c['end'], comma=False)}\n{c['text']}" for c in cues]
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
