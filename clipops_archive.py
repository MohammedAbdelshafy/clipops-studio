"""Backup + archive (round 2 #16): dated zip + hash manifest + restore.

Archive: project/assets/captions/final files zipped with a SHA-256
manifest. Restore verifies every hash before writing; a mismatch aborts
that file and is reported — never a silent corrupt restore.
"""
from __future__ import annotations

from datetime import date
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import time
import zipfile

MAX_ARCHIVE_FILES = 500
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_ARCHIVE_MEMBER_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_TOTAL_BYTES = 256 * 1024 * 1024


def _safe_member(name):
    """Reject absolute, traversal, drive-qualified and duplicate separators."""
    if not isinstance(name, str) or not name or chr(92) in name or ":" in name:
        raise ValueError("Archive member path is invalid")
    member = PurePosixPath(name)
    if member.is_absolute() or any(part in ("", ".", "..") for part in member.parts):
        raise ValueError("Archive member path must stay inside the restore folder")
    if member.as_posix() != name or name == "manifest.json":
        raise ValueError("Archive member path is not canonical or is reserved")
    return member


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def archive_project(files, out_dir, *, name="project", today=None):
    started = time.perf_counter()
    entries = []
    seen = set()
    for item in files:
        if isinstance(item, (tuple, list)) and len(item) == 2:
            path, arcname = Path(item[0]), str(item[1])
        else:
            path, arcname = Path(item), Path(item).name
        member = _safe_member(arcname)
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError(path)
        if member.as_posix() in seen:
            raise ValueError(f"duplicate archive member: {arcname}")
        seen.add(member.as_posix())
        entries.append((path, member.as_posix()))
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
        raise ValueError("Archive name must contain 1-80 letters, numbers, hyphens or underscores")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = (today or date.today()).isoformat()
    zip_path = out_dir / f"{name}-{stamp}.zip"
    manifest = {"name": name, "date": stamp,
                "files": {arcname: {"sha256": _sha256(path), "bytes": path.stat().st_size}
                          for path, arcname in entries}}
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, arcname in entries:
            archive.write(path, arcname)
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
    return {"archive": str(zip_path), "files": sorted(manifest["files"]),
            "seconds": round(time.perf_counter() - started, 3)}


def restore_archive(zip_path, dest_dir):
    started = time.perf_counter()
    dest_dir = Path(dest_dir).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    restored, failed = [], []
    with zipfile.ZipFile(zip_path) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_ARCHIVE_FILES:
            raise ValueError(f"Archive contains too many entries (max {MAX_ARCHIVE_FILES})")
        by_name = {}
        for info in infos:
            if info.filename in by_name:
                raise ValueError(f"Archive contains duplicate member: {info.filename}")
            by_name[info.filename] = info
        if "manifest.json" not in by_name:
            raise ValueError("Archive manifest is missing")
        manifest_info = by_name["manifest.json"]
        if manifest_info.file_size > MAX_MANIFEST_BYTES:
            raise ValueError("Archive manifest exceeds safe size limit")
        manifest_chunks = []
        manifest_bytes = 0
        with archive.open(manifest_info, "r") as stream:
            while True:
                chunk = stream.read(min(1 << 20, MAX_MANIFEST_BYTES + 1 - manifest_bytes))
                if not chunk:
                    break
                manifest_bytes += len(chunk)
                if manifest_bytes > MAX_MANIFEST_BYTES:
                    raise ValueError("Archive manifest expanded beyond safe size limit")
                manifest_chunks.append(chunk)
        manifest = json.loads(b"".join(manifest_chunks))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
            raise ValueError("Archive manifest is invalid")
        total_bytes = 0
        for name, meta in manifest["files"].items():
            member = _safe_member(name)
            info = by_name.get(name)
            if info is None or not isinstance(meta, dict):
                failed.append({"file": name, "reason": "missing archive member or metadata"})
                continue
            expected_bytes = meta.get("bytes")
            if info.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                raise ValueError(f"Archive member exceeds safe size limit: {name}")
            if type(expected_bytes) is not int or expected_bytes < 0 or info.file_size != expected_bytes:
                raise ValueError(f"Archive member size does not match manifest: {name}")
            total_bytes += info.file_size
            if total_bytes > MAX_ARCHIVE_TOTAL_BYTES:
                raise ValueError("Archive total uncompressed size exceeds safe limit")
            digest = hashlib.sha256()
            chunks = []
            read_bytes = 0
            with archive.open(info, "r") as stream:
                while True:
                    chunk = stream.read(1 << 20)
                    if not chunk:
                        break
                    read_bytes += len(chunk)
                    if read_bytes > MAX_ARCHIVE_MEMBER_BYTES or read_bytes > expected_bytes:
                        raise ValueError(f"Archive member expanded beyond safe size limit: {name}")
                    digest.update(chunk)
                    chunks.append(chunk)
            if read_bytes != expected_bytes:
                failed.append({"file": name, "reason": "byte-count mismatch"})
                continue
            if digest.hexdigest() != meta.get("sha256"):
                failed.append({"file": name, "reason": "sha256 mismatch"})
                continue
            target = dest_dir.joinpath(*member.parts)
            # Reject symlinks anywhere along the target parent chain inside dest_dir.
            probe = dest_dir
            for part in member.parts[:-1]:
                probe = probe / part
                if probe.is_symlink():
                    raise ValueError("Restore target escapes the selected folder")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.resolve().is_relative_to(dest_dir) or target.is_symlink():
                raise ValueError("Restore target escapes the selected folder")
            # Never overwrite an existing file during restore.
            with target.open("xb") as handle:
                for chunk in chunks:
                    handle.write(chunk)
            restored.append(name)
    return {"restored": restored, "failed": failed, "ok": not failed,
            "seconds": round(time.perf_counter() - started, 3)}
