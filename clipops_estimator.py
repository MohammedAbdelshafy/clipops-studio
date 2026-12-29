"""Job cost/time estimator (round 2 #14).

Estimates render time + output size per preset/profile from duration and
geometry, with stated assumptions. Optional tiny local ffmpeg benchmark
calibrates the speed factor; uncalibrated numbers are labelled estimates.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from clipops_presets import get_preset

# Rough x264 throughput at 1080p30 on a modest CPU, x realtime.
_SPEED = {("final", "cpu"): 0.6, ("preview", "cpu"): 3.0,
          ("final", "nvenc"): 4.0, ("preview", "nvenc"): 6.0,
          ("final", "qsv"): 3.0, ("preview", "qsv"): 5.0,
          ("final", "videotoolbox"): 3.0, ("preview", "videotoolbox"): 5.0}
# Typical video bitrate Mbps at CRF18/24 for talking-head content.
_BITRATE = {"final": 8.0, "preview": 3.5}


def estimate(duration_seconds, *, preset="reels", profile="final",
             encoder="cpu", speed_factor=None):
    p = get_preset(preset)
    if profile not in ("final", "preview"):
        raise ValueError("profile must be final or preview")
    pixels = p.width * p.height / (1920 * 1080)
    speed = speed_factor or _SPEED.get((profile, encoder), 1.0)
    render = duration_seconds / max(0.05, speed) * max(0.5, pixels)
    size_mb = duration_seconds * (_BITRATE[profile] * pixels + 0.192) / 8
    return {"preset": preset, "profile": profile, "encoder": encoder,
            "duration_seconds": duration_seconds,
            "estimated_render_seconds": round(render, 1),
            "estimated_size_mb": round(size_mb, 1),
            "calibrated": speed_factor is not None,
            "assumptions": "talking-head content, x264-class throughput; "
                           "estimate only, actual varies with content/CPU"}


def benchmark_speed(*, seconds=2, runner=subprocess.run):
    """Tiny local encode benchmark -> x-realtime factor, or None (reported)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "bench.mp4"
        started = time.perf_counter()
        result = runner(
            [ffmpeg, "-v", "error", "-nostdin", "-y", "-f", "lavfi",
             "-i", f"testsrc2=size=1080x1920:rate=30:duration={seconds}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
             str(dest)], capture_output=True, timeout=120,
            stdin=subprocess.DEVNULL)
        elapsed = time.perf_counter() - started
    if result.returncode or elapsed <= 0:
        return None
    return round(seconds / elapsed, 3)
