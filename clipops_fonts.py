"""Caption font resolution with explicit, logged fallback (enhancement 2).

Never silently substitutes: every resolution reports the requested family,
the family actually used, and whether a fallback happened, so a quality
downgrade (e.g. missing DejaVu on macOS) is visible in logs and reports.
macOS paths are best-effort and unvalidated on a real Mac.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
import shutil
import subprocess

LOG = logging.getLogger("clipops.fonts")

# Windows does not ship DejaVu/Liberation fonts. Use well-known installed system
# families as explicit, logged fallbacks so the desktop editor can render without
# requiring users to install an extra font package.
_WINDOWS_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"

# Ordered fallbacks per requested family. First existing file wins.
_FALLBACK_FILES = {
    "DejaVu Sans": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/opt/homebrew/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        "/usr/local/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        str(_WINDOWS_FONTS / "arialbd.ttf"),
        str(_WINDOWS_FONTS / "segoeuib.ttf"),
    ],
    "DejaVu Serif": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Times.ttc",
        str(_WINDOWS_FONTS / "georgiab.ttf"),
        str(_WINDOWS_FONTS / "timesbd.ttf"),
    ],
    "Liberation Sans": [
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        str(_WINDOWS_FONTS / "arialbd.ttf"),
        str(_WINDOWS_FONTS / "segoeuib.ttf"),
    ],
    "Noto Sans Arabic": [
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
        "/System/Library/Fonts/Supplemental/GeezaPro.ttc",
        str(_WINDOWS_FONTS / "arialuni.ttf"),
        str(_WINDOWS_FONTS / "arial.ttf"),
        str(_WINDOWS_FONTS / "tahomabd.ttf"),
    ],
}
_GENERIC = ["/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            str(_WINDOWS_FONTS / "arialbd.ttf"),
            str(_WINDOWS_FONTS / "segoeuib.ttf")]


def _fc_match(family):
    exe = shutil.which("fc-match")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--format=%{file}|%{family}", family + ":style=Bold"],
                             capture_output=True, text=True, timeout=5,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode or "|" not in out.stdout:
        return None
    path, matched = out.stdout.strip().split("|", 1)
    return path, matched.split(",")[0].strip()


def resolve_font(family, *, exists=None):
    """Return dict(path, requested, used_family, fallback, source) or raise.

    `exists` is injectable for tests. Raises RuntimeError when no usable
    font exists at all -- an explicit failure, never garbled captions.
    """
    exists = exists or (lambda p: Path(p).is_file())
    candidates = list(_FALLBACK_FILES.get(family, []))
    for path in candidates:
        if exists(path):
            fallback = family not in path and "dejavu" not in path.lower() \
                and "liberation" not in path.lower() and "noto" not in path.lower()
            result = {"path": path, "requested": family,
                      "used_family": family if not fallback else Path(path).stem,
                      "fallback": bool(fallback), "source": "known-path"}
            if fallback:
                LOG.warning("font_fallback requested=%r used=%r path=%s "
                            "(caption metrics may differ)", family,
                            result["used_family"], path)
            else:
                LOG.info("font_resolved requested=%r path=%s", family, path)
            return result
    matched = _fc_match(family)
    if matched and exists(matched[0]):
        fallback = matched[1].lower() != family.lower()
        result = {"path": matched[0], "requested": family,
                  "used_family": matched[1], "fallback": fallback,
                  "source": "fc-match"}
        if fallback:
            LOG.warning("font_fallback requested=%r used=%r path=%s",
                        family, matched[1], matched[0])
        return result
    for path in _GENERIC:
        if exists(path):
            LOG.warning("font_fallback requested=%r used=generic path=%s",
                        family, path)
            return {"path": path, "requested": family,
                    "used_family": Path(path).stem, "fallback": True,
                    "source": "generic"}
    raise RuntimeError(
        f"No usable caption font for {family!r}. Install DejaVu/Liberation "
        "(Linux: fonts-dejavu-core fonts-liberation; macOS: brew install "
        "--cask font-dejavu) -- captions are not rendered with a guessed font.")
