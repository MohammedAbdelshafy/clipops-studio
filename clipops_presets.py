"""Export presets (enhancement 4) with quality/speed profiles.

Quality-first defaults for final export, speed-first for preview/draft.
Presets are data + ffmpeg arg builders; existing render paths can adopt
them incrementally without changing current output contracts.
"""
from __future__ import annotations

from dataclasses import dataclass
import time

# Safe areas mirror pilot_edit.PLATFORMS fractions (left/right, bottom).
@dataclass(frozen=True)
class Preset:
    name: str
    width: int
    height: int
    fps: int
    loudness_i: float      # LUFS integrated target
    loudness_tp: float     # true-peak ceiling dBTP
    safe_x: float          # fraction of width kept clear each side
    safe_bottom: float     # fraction of height kept clear at bottom
    crf_final: int         # libx264 CRF, quality-first
    crf_preview: int       # libx264 CRF, speed-first draft
    x264_preset_final: str
    x264_preset_preview: str

PRESETS = {
    "reels":     Preset("reels", 1080, 1920, 30, -14.0, -1.0, .125, .25, 18, 24, "slow", "veryfast"),
    "tiktok":    Preset("tiktok", 1080, 1920, 30, -14.0, -1.0, .15, .245, 18, 24, "slow", "veryfast"),
    "shorts":    Preset("shorts", 1080, 1920, 30, -14.0, -1.0, .115, .225, 18, 24, "slow", "veryfast"),
    "square":    Preset("square", 1080, 1080, 30, -14.0, -1.0, .09, .12, 18, 24, "slow", "veryfast"),
    "landscape": Preset("landscape", 1920, 1080, 30, -16.0, -1.5, .08, .10, 18, 24, "slow", "veryfast"),
}
PROFILES = ("final", "preview")


def get_preset(name):
    try:
        return PRESETS[name]
    except KeyError:
        raise ValueError(f"Unknown export preset {name!r}; choose from {sorted(PRESETS)}") from None


def ffmpeg_args(name, profile="final", *, encoder="cpu", dry_run=False):
    """Return (args, report). Report states quality choices plainly; a
    preview profile is an explicit, reported quality/speed tradeoff."""
    if profile not in PROFILES:
        raise ValueError("profile must be 'final' or 'preview'")
    p = get_preset(name)
    started = time.perf_counter()
    crf = p.crf_final if profile == "final" else p.crf_preview
    xpreset = p.x264_preset_final if profile == "final" else p.x264_preset_preview
    if encoder == "cpu":
        video = ["-c:v", "libx264", "-preset", xpreset, "-crf", str(crf)]
    elif encoder == "nvenc":
        video = ["-c:v", "h264_nvenc", "-preset", "p6" if profile == "final" else "p4",
                 "-rc", "vbr", "-cq", str(crf), "-b:v", "0"]
    elif encoder == "qsv":
        video = ["-c:v", "h264_qsv", "-global_quality", str(crf)]
    elif encoder == "videotoolbox":
        # VideoToolbox has no CRF; -q:v 65 final / 50 preview (unvalidated on Mac).
        video = ["-c:v", "h264_videotoolbox", "-q:v", "65" if profile == "final" else "50"]
    else:
        raise ValueError(f"Unknown encoder {encoder!r}")
    args = ["-vf", f"scale={p.width}:{p.height}:flags=lanczos,fps={p.fps}",
            *video, "-pix_fmt", "yuv420p",
            "-af", f"loudnorm=I={p.loudness_i}:TP={p.loudness_tp}:LRA=11",
            "-c:a", "aac", "-b:a", "192k" if profile == "final" else "128k",
            "-movflags", "+faststart"]
    report = {"preset": p.name, "profile": profile, "encoder": encoder,
              "width": p.width, "height": p.height, "fps": p.fps,
              "loudness_i": p.loudness_i, "loudness_tp": p.loudness_tp,
              "safe_x_px": round(p.width * p.safe_x),
              "safe_bottom_px": round(p.height * p.safe_bottom),
              "quality_note": ("quality-first final export" if profile == "final"
                               else "SPEED-FIRST preview: lower quality, do not deliver"),
              "dry_run": dry_run,
              "build_seconds": round(time.perf_counter() - started, 6)}
    return args, report


def stream_copy_safe(src_width, src_height, src_fps, name):
    """True when re-encoding can be skipped entirely (big speed win, zero
    quality loss) because the source already matches the preset geometry."""
    p = get_preset(name)
    return (src_width, src_height) == (p.width, p.height) and abs(src_fps - p.fps) < 0.01
