"""Proxy workflow (round 2 #11): edit fast, export from original.

Low-res proxy generation via ffmpeg (graceful reported skip), proxy<->
original mapping, and a hard rule: final export source is always the
original, never the proxy (no silent quality loss).
"""
from __future__ import annotations

from clipops_media_guard import MEDIA_INPUT_OPTIONS

import json
import logging
from pathlib import Path
import shutil
import subprocess
import time

LOG = logging.getLogger("clipops.proxy")
PROXY_HEIGHT = 540


def proxy_command(src, dest, *, height=PROXY_HEIGHT):
    """Speed-first proxy encode: veryfast, CRF 28, AAC 96k. Labelled draft."""
    return ["ffmpeg", "-v", "error", "-nostdin", "-y", *MEDIA_INPUT_OPTIONS, "-i", str(src),
            "-vf", f"scale=-2:{height}", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "28",
            "-c:a", "aac", "-b:a", "96k", str(dest)]


def make_proxy(src, proxy_dir, *, runner=subprocess.run):
    started = time.perf_counter()
    src = Path(src)
    if not src.is_file():
        raise FileNotFoundError(src)
    proxy_dir = Path(proxy_dir)
    proxy_dir.mkdir(parents=True, exist_ok=True)
    dest = proxy_dir / (src.stem + "-proxy.mp4")
    if not shutil.which("ffmpeg"):
        LOG.warning("proxy skipped: ffmpeg not found")
        return {"proxy": None, "skipped": True, "reason": "ffmpeg not found",
                "original": str(src)}
    result = runner(proxy_command(src, dest), capture_output=True,
                    timeout=600, stdin=subprocess.DEVNULL)
    if result.returncode or not dest.is_file():
        reason = result.stderr.decode("utf-8", "replace")[-200:]
        LOG.warning("proxy failed for %s: %s", src, reason)
        return {"proxy": None, "skipped": True, "reason": reason,
                "original": str(src)}
    mapping = {"original": str(src), "proxy": str(dest),
               "proxy_height": PROXY_HEIGHT,
               "quality_note": "SPEED-FIRST proxy for editing only; "
                               "final export always from original"}
    (proxy_dir / (src.stem + "-proxy.json")).write_text(
        json.dumps(mapping, indent=2), encoding="utf-8")
    return {**mapping, "skipped": False,
            "seconds": round(time.perf_counter() - started, 3)}


def final_export_source(mapping):
    """The only acceptable final-export input: the original file."""
    original = mapping.get("original")
    if not original:
        raise ValueError("mapping has no original; refusing proxy export")
    return original
