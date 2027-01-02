"""Delivery pack (enhancement 8): folder/zip with video(s), caption text,
hashtags, and a high-quality thumbnail frame. Graceful skips are reported,
never silent. Supports --dry-run planning (extra)."""
from __future__ import annotations

from clipops_media_guard import MEDIA_INPUT_OPTIONS

import logging
from pathlib import Path
import shutil
import subprocess
import time
import zipfile

LOG = logging.getLogger("clipops.delivery_pack")


def extract_thumbnail(video, dest, *, at_seconds=0.5):
    """Full-resolution PNG frame (quality-first). Returns path or None."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        LOG.warning("thumbnail skipped: ffmpeg not found")
        return None
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-nostdin", *MEDIA_INPUT_OPTIONS,
         "-ss", str(at_seconds), "-i", str(video), "-frames:v", "1", "-q:v", "2", str(dest)],
        capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    if (result.returncode or not Path(dest).is_file()) and at_seconds > 0:
        return extract_thumbnail(video, dest, at_seconds=0)  # short clip: first frame
    if result.returncode or not Path(dest).is_file():
        LOG.warning("thumbnail skipped for %s: %s", video,
                    result.stderr.decode("utf-8", "replace")[-200:])
        return None
    return Path(dest)


def build_pack(videos, out_dir, *, caption_text="", hashtags=(),
               zip_pack=True, dry_run=False, thumbnail_at=0.5):
    started = time.perf_counter()
    videos = [Path(v) for v in videos]
    for video in videos:
        if not video.is_file():
            raise FileNotFoundError(video)
    plan = {"videos": [v.name for v in videos],
            "files": [v.name for v in videos] + ["caption.txt", "hashtags.txt"]
                     + [v.stem + "-thumbnail.png" for v in videos],
            "zip": zip_pack, "dry_run": dry_run}
    if dry_run:
        return {**plan, "written": [], "skipped": [], "seconds": 0.0}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written, skipped = [], []
    for video in videos:
        dest = out_dir / video.name
        shutil.copy2(video, dest)
        written.append(dest.name)
        thumb = extract_thumbnail(video, out_dir / (video.stem + "-thumbnail.png"),
                                  at_seconds=thumbnail_at)
        if thumb:
            written.append(thumb.name)
        else:
            skipped.append(video.stem + "-thumbnail.png")
    (out_dir / "caption.txt").write_text(caption_text, encoding="utf-8")
    tags = " ".join(t if t.startswith("#") else "#" + t for t in hashtags)
    (out_dir / "hashtags.txt").write_text(tags + "\n", encoding="utf-8")
    written += ["caption.txt", "hashtags.txt"]
    zip_path = None
    if zip_pack:
        zip_path = out_dir.with_suffix(".zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in written:
                archive.write(out_dir / name, name)
    return {**plan, "written": written, "skipped": skipped,
            "zip_path": str(zip_path) if zip_path else None,
            "seconds": round(time.perf_counter() - started, 3)}
