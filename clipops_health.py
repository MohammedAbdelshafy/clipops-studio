"""One-click health check (enhancement 3). Fast (<1s typical): version and
PATH probes only, no encodes. Plain PASS/FAIL lines plus structured dict.
"""
from __future__ import annotations

import http.client
import shutil
import socket
import sys
import time
from pathlib import Path


def _port_free(port):
    with socket.socket() as sock:
        sock.settimeout(0.2)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _port_health(port):
    if _port_free(port):
        return True, "free"
    # The local desk naturally owns its configured port while it is running.
    # Distinguish that healthy state from an unrelated service occupying it.
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=0.25)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            body = response.read(8192)
        finally:
            connection.close()
        if response.status == 200 and b"ClipOps Studio" in body:
            return True, "ClipOps Studio already running on this port"
    except (OSError, http.client.HTTPException):
        pass
    return False, "already in use by another service"


def health_check(*, port=8765, root=None, min_free_gb=2.0):
    started = time.perf_counter()
    checks = []

    def add(name, ok, detail, fix=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "fix": fix})

    v = sys.version_info
    add("python", v >= (3, 11), f"{v.major}.{v.minor}.{v.micro}",
        "Install Python 3.11+ (Windows: winget install Python.Python.3.11 · macOS: brew install python@3.12 · Ubuntu: sudo apt-get install python3)")
    for tool in ("ffmpeg", "ffprobe"):
        path = shutil.which(tool)
        add(tool, path, path or "not found",
            "Windows: winget install Gyan.FFmpeg · macOS: brew install ffmpeg · Ubuntu: sudo apt-get install ffmpeg")
    try:
        from clipops_fonts import resolve_font
        font = resolve_font("DejaVu Sans")
        add("caption_font", True,
            f"{font['used_family']} ({font['path']})"
            + (" [FALLBACK - metrics may differ]" if font["fallback"] else ""))
    except Exception as exc:  # explicit, not silent
        add("caption_font", False, str(exc))
    port_ok, port_detail = _port_health(port)
    add(f"port_{port}", port_ok, port_detail,
        "Stop the other process or choose another port")
    target = Path(root or Path.home())
    try:
        free_gb = shutil.disk_usage(target).free / 1024**3
        add("disk_space", free_gb >= min_free_gb, f"{free_gb:.1f} GB free at {target}",
            f"Free at least {min_free_gb} GB before rendering")
    except OSError as exc:
        add("disk_space", False, str(exc))
    try:
        import PIL  # noqa: F401
        add("pillow", True, "installed")
    except ImportError:
        add("pillow", False, "not installed",
            "START_CLIPOPS.sh installs it into .venv on first launch")
    ok = all(c["ok"] for c in checks)
    return {"ok": ok, "checks": checks,
            "seconds": round(time.perf_counter() - started, 3)}


def format_report(report):
    lines = [f"{'PASS' if c['ok'] else 'FAIL'}  {c['name']}: {c['detail']}"
             + (f"\n      fix: {c['fix']}" if not c["ok"] and c["fix"] else "")
             for c in report["checks"]]
    lines.append(f"{'ALL CHECKS PASSED' if report['ok'] else 'SOME CHECKS FAILED'} "
                 f"in {report['seconds']}s")
    return "\n".join(lines)


if __name__ == "__main__":
    result = health_check()
    print(format_report(result))
    raise SystemExit(0 if result["ok"] else 1)
