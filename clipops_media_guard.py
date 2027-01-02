"""Shared FFmpeg input hardening for untrusted customer media.

Mirrors pilot_qc.MEDIA_INPUT_OPTIONS so tool modules (audio QC, proxy,
reframe, thumbnails) get the same protocol/format/stream/pixel limits as
core intake instead of opening containers unrestricted.
"""
from __future__ import annotations

MEDIA_INPUT_OPTIONS = (
    "-protocol_whitelist", "file",
    "-format_whitelist", "mov,matroska,webm",
    "-max_streams", "32",
    "-threads", "2",
    "-max_pixels", str(7680 * 4320),
    "-max_alloc", "268435456",
)
