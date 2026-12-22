"""Moe's Mac test kit (round 3 #4): one command, one report file to send back.

    python3 clipops_test_kit.py [report-dir]

Runs health check, encoder probes (incl. VideoToolbox on macOS), and a short
test render; writes clipops-test-report.json + .txt with versions, timings,
pass/fail. Unvalidated on a real Mac until Moe runs it — the report says so
when platform is darwin and this is its first run there.
"""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

import clipops_health as health
import clipops_presets as presets


def _version(cmd):
    path = shutil.which(cmd)
    if not path:
        return None
    try:
        out = subprocess.run([path, "-version"], capture_output=True, text=True,
                             timeout=15)
        return (out.stdout or out.stderr).splitlines()[0][:160]
    except Exception as exc:  # reported, never silent
        return f"error: {exc}"


def encoder_probe(encoder):
    """2s synthetic encode; returns ok/seconds/error. Quality settings match
    the final profile so a pass means the real path works."""
    if not shutil.which("ffmpeg"):
        return {"encoder": encoder, "ok": False, "error": "ffmpeg not found"}
    args, _ = presets.ffmpeg_args("reels", "final", encoder=encoder)
    started = time.perf_counter()
    with __import__("tempfile").TemporaryDirectory() as tmp:
        dest = Path(tmp) / "probe.mp4"
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi",
             "-i", "testsrc2=size=720x1280:rate=30:duration=2",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
             *args, "-shortest", str(dest)],
            capture_output=True, text=True, timeout=180)
        ok = result.returncode == 0 and dest.is_file() and dest.stat().st_size > 0
        return {"encoder": encoder, "ok": bool(ok),
                "seconds": round(time.perf_counter() - started, 2),
                "bytes": dest.stat().st_size if dest.is_file() else 0,
                "error": None if ok else result.stderr[-300:]}


def run_test_kit(out_dir="."):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    system = platform.system()
    encoders = ["cpu"] + (["videotoolbox"] if system == "Darwin" else [])
    probes = [encoder_probe(e) for e in encoders]
    report = {
        "platform": system, "platform_detail": platform.platform(),
        "machine": platform.machine(), "python": sys.version.split()[0],
        "ffmpeg": _version("ffmpeg"), "ffprobe": _version("ffprobe"),
        "health": health.health_check(),
        "encoder_probes": probes,
        "test_render_ok": any(p["ok"] for p in probes),
        "seconds": round(time.perf_counter() - started, 2),
        "validation_note": ("First run on this machine is the validation; "
                            "macOS/Apple Silicon were unvalidated before it."
                            if system == "Darwin" else
                            "Not macOS: VideoToolbox not probed."),
    }
    report["ok"] = bool(report["health"]["ok"] and report["test_render_ok"])
    (out / "clipops-test-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    lines = [f"ClipOps test kit — {'PASS' if report['ok'] else 'FAIL'}",
             f"Platform: {report['platform_detail']} ({report['machine']})",
             f"Python: {report['python']} · ffmpeg: {report['ffmpeg']}",
             health.format_report(report["health"])]
    lines += [f"Encoder {p['encoder']}: {'PASS' if p['ok'] else 'FAIL'} "
              f"in {p['seconds']}s" + (f" — {p['error']}" if p["error"] else "")
              for p in probes]
    lines.append(report["validation_note"])
    lines.append("Send clipops-test-report.json back to Mohammed.")
    (out / "clipops-test-report.txt").write_text("\n".join(lines) + "\n",
                                                 encoding="utf8")
    return report


if __name__ == "__main__":
    result = run_test_kit(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(Path(sys.argv[1] if len(sys.argv) > 1 else ".",
               "clipops-test-report.txt").read_text(encoding="utf8"))
    raise SystemExit(0 if result["ok"] else 1)
