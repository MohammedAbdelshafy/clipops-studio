"""Round-3 end-to-end demo + before/after proof page.

Synthetic fixture only (ffmpeg test source + sine tone, invented transcript):
long video in -> 3 clip proposals -> one real rendered vertical with burned
captions via the quality-first preset -> posting pack + delivery pack out.
No client footage, no performance claims; proof page labels itself synthetic.
"""
from __future__ import annotations

import html
import json
import shutil
import subprocess
import time
from pathlib import Path

import clipops_delivery_pack as delivery_pack
import clipops_moments as moments
import clipops_posting as posting
import clipops_presets as presets
from clipops_fonts import resolve_font

CUES = [
    {"start": i * 6.0, "end": i * 6.0 + 5.0,
     "text": text}
    for i, text in enumerate([
        "Why do most creators fail in the first 3 seconds?",
        "They start slow and viewers scroll away fast.",
        "Here is the fix: open with the result first.",
        "Step one, state the mistake your viewer makes.",
        "Step two, show the proof before the explanation.",
        "Never bury the secret at the end of the video.",
        "Save this checklist and use it on every clip.",
        "That is how a 30 second clip earns a follow.",
        "Why does proof beat promises every single time?",
        "Show the result in 5 seconds, then explain it.",
        "Stop guessing and measure every hook you post.",
        "The mistake is hiding your best line last.",
    ])]


def _run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-400:]}")
    return result


def make_source(dest, seconds=72):
    _run(["ffmpeg", "-v", "error", "-nostdin", "-y",
          "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=30:duration={seconds}",
          "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}",
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
          "-c:a", "aac", "-shortest", str(dest)])
    return dest


def _filter_path(path):
    """Escape a local path for FFmpeg filter-option syntax on Windows and POSIX."""
    return str(path).replace("\\", "/").replace(":", r"\:")


def render_vertical(source, dest, clip, preset_name="reels"):
    """Real render: crop/scale via preset args + burned caption (hook)."""
    args, report = presets.ffmpeg_args(preset_name, "final")
    font = _filter_path(resolve_font("DejaVu Sans")["path"])
    caption = clip["hook"].replace("'", "").replace(":", " ")[:60]
    drawtext = (f"drawtext=fontfile='{font}':text='{caption}':fontsize=54:"
                f"fontcolor=white:borderw=3:x=(w-text_w)/2:y=h*0.62")
    # Replace preset -vf with crop-to-vertical + scale + caption.
    vf_index = args.index("-vf")
    args[vf_index + 1] = ("crop=ih*9/16:ih,scale=1080:1920:flags=lanczos,"
                          f"fps=30,{drawtext}")
    _run(["ffmpeg", "-v", "error", "-nostdin", "-y",
          "-ss", str(clip["start"]), "-to", str(clip["end"]), "-i", str(source),
          *args, str(dest)])
    return report


def proof_page(source_name, rendered_name, proposals, pack_files, timings):
    rows = "".join(
        f"<tr><td>{p['start']}–{p['end']}s</td><td>{html.escape(p['hook'])}</td>"
        f"<td>{p['score']}</td></tr>" for p in proposals)
    files = "".join(f"<li>{html.escape(f)}</li>" for f in pack_files)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>ClipOps before/after — synthetic demo</title>
<style>body{{font:16px system-ui;max-width:60rem;margin:2rem auto;padding:0 1rem}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:1rem}}video{{width:100%}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:.4rem}}</style></head>
<body><h1>ClipOps before / after</h1>
<p><strong>Synthetic demo only.</strong> Test-pattern footage and an invented
transcript generated locally. No client footage, no audience results, no
performance claims. This page proves the pipeline runs end to end.</p>
<div class="grid"><figure><figcaption>Before: long landscape source ({html.escape(source_name)})</figcaption>
<video controls src="{html.escape(source_name)}"></video></figure>
<figure><figcaption>After: vertical render, captions burned, quality-first preset ({html.escape(rendered_name)})</figcaption>
<video controls src="{html.escape(rendered_name)}"></video></figure></div>
<h2>Clip proposals (heuristics — a human picks)</h2>
<table><tr><th>Range</th><th>Hook</th><th>Score</th></tr>{rows}</table>
<h2>Delivery pack contents</h2><ul>{files}</ul>
<p>Timings: {html.escape(json.dumps(timings))}</p></body></html>"""


def run_demo(out_dir):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required for the demo (brew install ffmpeg on macOS)")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    timings = {}
    t0 = time.perf_counter()
    source = make_source(out / "demo-source.mp4")
    timings["source_seconds"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    proposals = moments.propose_clips(CUES, count=3, min_seconds=10,
                                     max_seconds=16)["clips"]
    if len(proposals) < 3:  # widen rather than fake proposals
        proposals = moments.propose_clips(CUES, count=3, min_seconds=6,
                                          max_seconds=16)["clips"]
    timings["proposals_seconds"] = round(time.perf_counter() - t0, 3)
    if not proposals:
        raise RuntimeError("No clip proposals from demo transcript")
    t0 = time.perf_counter()
    rendered = out / "demo-vertical.mp4"
    report = render_vertical(source, rendered, proposals[0])
    timings["render_seconds"] = round(time.perf_counter() - t0, 2)
    pack_posting = posting.build_posting_pack(
        "reels", title="Demo clip", hook=proposals[0]["hook"], topic="creator hooks")
    (out / "posting-pack.json").write_text(
        json.dumps(pack_posting, indent=2, ensure_ascii=False), encoding="utf8")
    pack = delivery_pack.build_pack(
        [rendered], out / "delivery-pack",
        caption_text=proposals[0]["text"], hashtags=pack_posting["hashtags"])
    (out / "proof.html").write_text(
        proof_page(source.name, rendered.name, proposals, pack["written"], timings),
        encoding="utf8")
    result = {"out_dir": str(out), "proposals": proposals,
              "rendered": rendered.name,
              "rendered_bytes": rendered.stat().st_size,
              "source_bytes": source.stat().st_size,
              "preset_report": report, "posting_pack": pack_posting,
              "delivery_pack_files": pack["written"],
              "delivery_pack_skipped": pack["skipped"],
              "proof_page": "proof.html", "timings": timings,
              "label": "synthetic demo; no client claims"}
    (out / "demo-report.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")
    return result


if __name__ == "__main__":
    import sys
    print(json.dumps(run_demo(sys.argv[1] if len(sys.argv) > 1 else "demo-out"),
                     indent=2, ensure_ascii=False))
