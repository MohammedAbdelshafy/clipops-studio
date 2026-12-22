"""Backup + archive (round 2 #16): dated zip + hash manifest + restore.

Archive: project/assets/captions/final files zipped with a SHA-256
manifest. Restore verifies every hash before writing; a mismatch aborts
that file and is reported — never a silent corrupt restore.
"""
from __future__ import annotations

from datetime import date
import hashlib
import json
from pathlib import Path
import time
import zipfile


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def archive_project(files, out_dir, *, name="project", today=None):
    started = time.perf_counter()
    files = [Path(f) for f in files]
    for f in files:
        if not f.is_file():
            raise FileNotFoundError(f)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = (today or date.today()).isoformat()
    zip_path = out_dir / f"{name}-{stamp}.zip"
    manifest = {"name": name, "date": stamp,
                "files": {f.name: {"sha256": _sha256(f), "bytes": f.stat().st_size}
                          for f in files}}
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for f in files:
            archive.write(f, f.name)
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
    return {"archive": str(zip_path), "files": sorted(manifest["files"]),
            "seconds": round(time.perf_counter() - started, 3)}


def restore_archive(zip_path, dest_dir):
    started = time.perf_counter()
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    restored, failed = [], []
    with zipfile.ZipFile(zip_path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for name, meta in manifest["files"].items():
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != meta["sha256"]:
                failed.append({"file": name, "reason": "sha256 mismatch"})
                continue
            (dest_dir / name).write_bytes(data)
            restored.append(name)
    return {"restored": restored, "failed": failed, "ok": not failed,
            "seconds": round(time.perf_counter() - started, 3)}
