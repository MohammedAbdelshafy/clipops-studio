"""Client approval pack (round 2 #13): static preview page, no server.

Self-contained HTML (inline CSS, local relative video reference, zero
external calls) + approve/request-changes notes file. Client opens the
file, watches, writes notes back. No account, no hosting, no tracking.
"""
from __future__ import annotations

import html
from pathlib import Path
import time

_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — approval preview</title>
<style>body{{font-family:system-ui,sans-serif;background:#111;color:#eee;
margin:0;padding:24px}}video{{max-width:min(420px,100%);border-radius:12px}}
.card{{max-width:720px;margin:auto}}textarea{{width:100%;min-height:120px}}
.note{{color:#aaa;font-size:14px}}</style></head><body><div class="card">
<h1>{title}</h1><p class="note">Preview for approval — {note}</p>
<video controls src="{video}"></video>
<h2>Your decision</h2>
<p>Reply with <b>APPROVED</b>, or list changes with timestamps in
<code>approval-notes.txt</code> beside this file.</p>
<textarea placeholder="e.g. 0:04 — change hook text to ..."></textarea>
</div></body></html>
"""


def build_approval_pack(video, out_dir, *, title="Clip preview",
                        note="watermarked preview, final delivered clean"):
    started = time.perf_counter()
    video = Path(video)
    if not video.is_file():
        raise FileNotFoundError(video)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = out_dir / "approval.html"
    page.write_text(_TEMPLATE.format(
        title=html.escape(title), note=html.escape(note),
        video=html.escape(video.name)), encoding="utf-8")
    notes = out_dir / "approval-notes.txt"
    if not notes.exists():
        notes.write_text("Decision: APPROVED / CHANGES\n\nChanges "
                         "(timestamp — change):\n", encoding="utf-8")
    return {"page": str(page), "notes": str(notes), "video": video.name,
            "external_calls": 0,
            "seconds": round(time.perf_counter() - started, 6)}
