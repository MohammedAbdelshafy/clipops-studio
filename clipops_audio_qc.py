"""Loudness + audio QC report (round 2 #4) via ffmpeg loudnorm analysis.

Measures integrated loudness, true peak, LRA and silence ratio; pass/fail
against preset targets. Graceful, reported skip when ffmpeg or the file
is unavailable — never a silent pass.
"""
from __future__ import annotations

from clipops_media_guard import MEDIA_INPUT_OPTIONS

import json
import logging
from pathlib import Path
import re
import shutil
import subprocess
import time

LOG = logging.getLogger("clipops.audio_qc")
_SILENCE = re.compile(r"silence_duration:\s*([\d.]+)")


def parse_loudnorm(stderr_text):
    """Extract the loudnorm JSON block from ffmpeg stderr. Pure/testable."""
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr_text, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return {"integrated_lufs": float(data["input_i"]),
            "true_peak_dbtp": float(data["input_tp"]),
            "lra": float(data.get("input_lra", 0)),
            "threshold": float(data.get("input_thresh", 0))}


def judge(measured, *, target_i=-14.0, target_tp=-1.0, silence_ratio=0.0):
    issues = []
    if abs(measured["integrated_lufs"] - target_i) > 1.0:
        issues.append(f"loudness {measured['integrated_lufs']:.1f} LUFS "
                      f"vs target {target_i} (±1)")
    if measured["true_peak_dbtp"] > target_tp:
        issues.append(f"true peak {measured['true_peak_dbtp']:.1f} dBTP "
                      f"above ceiling {target_tp} (clipping risk)")
    if silence_ratio > 0.35:
        issues.append(f"silence ratio {silence_ratio:.0%} > 35%")
    return {"ok": not issues, "issues": issues}


def analyze_audio(path, *, preset="reels", runner=subprocess.run):
    started = time.perf_counter()
    from clipops_presets import get_preset
    p = get_preset(preset)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not Path(path).is_file():
        reason = "ffmpeg not found" if not ffmpeg else f"file not found: {path}"
        LOG.warning("audio QC skipped: %s", reason)
        return {"ok": None, "skipped": True, "reason": reason,
                "seconds": round(time.perf_counter() - started, 3)}
    result = runner(
        [ffmpeg, "-v", "info", "-nostdin", *MEDIA_INPUT_OPTIONS, "-i", str(path), "-vn",
         "-af", f"loudnorm=I={p.loudness_i}:TP={p.loudness_tp}:LRA=11:print_format=json,"
                "silencedetect=noise=-45dB:d=0.5",
         "-f", "null", "-"],
        capture_output=True, timeout=300, stdin=subprocess.DEVNULL)
    stderr = result.stderr.decode("utf-8", "replace")
    measured = parse_loudnorm(stderr)
    if measured is None:
        return {"ok": None, "skipped": True,
                "reason": "loudnorm analysis produced no measurements",
                "seconds": round(time.perf_counter() - started, 3)}
    dur = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", stderr)
    total = (int(dur.group(1)) * 3600 + int(dur.group(2)) * 60
             + float(dur.group(3))) if dur else 0
    silence = sum(float(s) for s in _SILENCE.findall(stderr))
    ratio = silence / total if total else 0.0
    verdict = judge(measured, target_i=p.loudness_i, target_tp=p.loudness_tp,
                    silence_ratio=ratio)
    return {**verdict, "measured": measured, "silence_ratio": round(ratio, 3),
            "preset": preset, "skipped": False,
            "seconds": round(time.perf_counter() - started, 3)}
