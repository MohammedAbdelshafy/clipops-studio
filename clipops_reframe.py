"""Scene detection + smart reframing (round 2 #8).

Reframing math keeps a focal point (face box center when supplied, else
frame center / manual point) inside a 9:16 crop. No face-detection model
is bundled: focal input is explicit and labelled. Scene cuts parsed from
ffmpeg select/scene metadata when available.
"""
from __future__ import annotations

from clipops_media_guard import MEDIA_INPUT_OPTIONS

import logging
import re
import shutil
import subprocess
import time

LOG = logging.getLogger("clipops.reframe")


def crop_window(src_w, src_h, *, target_ratio=9 / 16, focal_x=0.5, focal_y=0.5):
    """Largest target-ratio crop inside the source, centered on the focal
    point and clamped to frame edges. Returns dict incl. ffmpeg crop arg."""
    if src_w <= 0 or src_h <= 0:
        raise ValueError("source dimensions must be positive")
    if src_w / src_h > target_ratio:
        crop_h, crop_w = src_h, int(src_h * target_ratio)
    else:
        crop_w, crop_h = src_w, int(src_w / target_ratio)
    crop_w -= crop_w % 2
    crop_h -= crop_h % 2
    x = int(min(max(focal_x * src_w - crop_w / 2, 0), src_w - crop_w))
    y = int(min(max(focal_y * src_h - crop_h / 2, 0), src_h - crop_h))
    return {"x": x, "y": y, "width": crop_w, "height": crop_h,
            "focal": {"x": focal_x, "y": focal_y},
            "focal_source": "supplied point/face box (no bundled face model)",
            "ffmpeg_crop": f"crop={crop_w}:{crop_h}:{x}:{y}"}


def parse_scene_cuts(stderr_text):
    """Parse pts_time values from ffmpeg metadata=print scene output."""
    return sorted({round(float(t), 3) for t in
                   re.findall(r"pts_time:([\d.]+)", stderr_text)})


def detect_scenes(path, *, threshold=0.4, runner=subprocess.run):
    started = time.perf_counter()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        LOG.warning("scene detection skipped: ffmpeg not found")
        return {"cuts": [], "skipped": True, "reason": "ffmpeg not found",
                "seconds": 0.0}
    result = runner(
        [ffmpeg, "-v", "info", "-nostdin", *MEDIA_INPUT_OPTIONS, "-i", str(path), "-an",
         "-vf", f"select='gt(scene,{threshold})',metadata=print",
         "-f", "null", "-"],
        capture_output=True, timeout=300, stdin=subprocess.DEVNULL)
    cuts = parse_scene_cuts(result.stderr.decode("utf-8", "replace"))
    return {"cuts": cuts, "skipped": False, "threshold": threshold,
            "seconds": round(time.perf_counter() - started, 3)}
