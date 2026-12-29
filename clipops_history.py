"""Private, compressed and revision-guarded project undo/redo.

The journal stores editorial metadata and transcript revisions only. Source
media and rendered files are never copied into history. A restore always
invalidates renders, QC, caption attestations and approvals.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import re
import tempfile
import uuid
from pathlib import Path

import pilot

MAX_HISTORY = 50
MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024
MAX_COMPRESSED_SNAPSHOT_BYTES = 16 * 1024 * 1024
MAX_HISTORY_BYTES = 256 * 1024 * 1024
LOG = logging.getLogger("clipops.history")
HISTORY_DIR = ".clipops-history"
SNAPSHOT_DIR = "snapshots"
HISTORY_FILE = "history.json"
SNAPSHOT_NAME = re.compile(r"^[a-f0-9]{32}\.json\.gz$")


def project_revision(state: dict) -> str:
    payload = json.dumps(
        state, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return pilot.hashlib.sha256(payload).hexdigest()


def _paths(directory: Path):
    folder = directory / HISTORY_DIR
    if folder.is_symlink():
        raise ValueError("Project history cannot be a linked directory.")
    folder.mkdir(mode=0o700, exist_ok=True)
    snapshots = folder / SNAPSHOT_DIR
    if snapshots.is_symlink():
        raise ValueError("Project snapshots cannot be a linked directory.")
    snapshots.mkdir(mode=0o700, exist_ok=True)
    index = folder / HISTORY_FILE
    if index.is_symlink():
        raise ValueError("Project history cannot be a linked file.")
    return folder, snapshots, index


def _empty_index():
    return {"schema_version": 1, "undo": [], "redo": []}


def _read_index(directory: Path):
    _, _, path = _paths(directory)
    if not path.exists():
        return path, _empty_index()
    index = pilot.load_json(path, maximum=4 * 1024 * 1024)
    if (not isinstance(index, dict) or index.get("schema_version") != 1
            or not isinstance(index.get("undo"), list)
            or not isinstance(index.get("redo"), list)):
        raise ValueError("Project edit history is damaged or unsupported.")
    for stack_name in ("undo", "redo"):
        entries = index[stack_name]
        if len(entries) > MAX_HISTORY:
            raise ValueError("Project edit history exceeds the supported depth.")
        for entry in entries:
            if (not isinstance(entry, dict)
                    or not isinstance(entry.get("snapshot_file"), str)
                    or not SNAPSHOT_NAME.fullmatch(entry["snapshot_file"])
                    or not isinstance(entry.get("revision"), str)
                    or not re.fullmatch(r"[a-f0-9]{32}", entry["revision"])
                    or not isinstance(entry.get("at"), str)
                    or not isinstance(entry.get("fields"), list)
                    or len(entry["fields"]) > 32
                    or any(not isinstance(field, str) or len(field) > 64 for field in entry["fields"])
                    or entry.get("candidate") is not None
                       and (not isinstance(entry.get("candidate"), str) or len(entry["candidate"]) > 32)):
                raise ValueError("Project edit history contains an invalid entry or snapshot reference.")
    return path, index


def _atomic_write(path: Path, payload: bytes):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        pilot.replace_file(temporary, path)
        pilot.sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def _transcript_rows(directory: Path, state: dict):
    filename = state.get("transcript_file")
    if filename is None:
        return None
    if (not isinstance(filename, str) or Path(filename).name != filename
            or not re.fullmatch(r"transcript-[a-f0-9]{32}\.json", filename)):
        raise ValueError("Project transcript reference is invalid; refusing to snapshot it.")
    path = directory / filename
    if path.is_symlink() or not path.is_file():
        raise ValueError("Current project transcript is unavailable; refusing to create an incomplete undo step.")
    rows = pilot.load_json(path, maximum=MAX_SNAPSHOT_BYTES)
    if not isinstance(rows, list):
        raise ValueError("Current project transcript is invalid.")
    return rows


def _write_snapshot(directory: Path, state: dict):
    _, snapshots, _ = _paths(directory)
    if not isinstance(state, dict) or not isinstance(state.get("id"), str):
        raise ValueError("Project state is not valid for a history snapshot.")
    payload = json.dumps({
        "schema_version": 1,
        "state": state,
        "transcript_segments": _transcript_rows(directory, state),
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(payload) > MAX_SNAPSHOT_BYTES:
        raise ValueError("Project metadata is too large for a safe undo snapshot (64 MiB maximum).")
    compressed = gzip.compress(payload, compresslevel=6, mtime=0)
    if len(compressed) > MAX_COMPRESSED_SNAPSHOT_BYTES:
        raise ValueError("Compressed project history exceeds the safe 16 MiB snapshot limit.")
    filename = uuid.uuid4().hex + ".json.gz"
    path = snapshots / filename
    try:
        _atomic_write(path, compressed)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return filename


def _load_snapshot(directory: Path, filename: str, project_id: str):
    if not isinstance(filename, str) or not SNAPSHOT_NAME.fullmatch(filename):
        raise ValueError("History snapshot name is invalid.")
    _, snapshots, _ = _paths(directory)
    path = snapshots / filename
    if path.is_symlink() or not path.is_file():
        raise ValueError("History snapshot is missing or linked.")
    if path.stat().st_size > MAX_COMPRESSED_SNAPSHOT_BYTES:
        raise ValueError("History snapshot exceeds the compressed size limit.")
    try:
        with gzip.open(path, "rb") as stream:
            payload = stream.read(MAX_SNAPSHOT_BYTES + 1)
    except (OSError, EOFError) as exc:
        raise ValueError("History snapshot is corrupt.") from exc
    if len(payload) > MAX_SNAPSHOT_BYTES:
        raise ValueError("History snapshot expands beyond the safe size limit.")
    try:
        snapshot = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("History snapshot is not valid UTF-8 JSON.") from exc
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1
            or not isinstance(snapshot.get("state"), dict)
            or snapshot["state"].get("id") != project_id):
        raise ValueError("History snapshot is invalid or belongs to another project.")
    rows = snapshot.get("transcript_segments")
    if rows is not None and not isinstance(rows, list):
        raise ValueError("History transcript payload is invalid.")
    return snapshot


def _entry(snapshot_file: str, entry: dict):
    return {
        "revision": uuid.uuid4().hex,
        "snapshot_file": snapshot_file,
        "at": entry.get("at", pilot.now()),
        "candidate": entry.get("candidate"),
        "fields": entry.get("fields", []),
    }


def _referenced(index: dict):
    return {
        entry["snapshot_file"]
        for stack_name in ("undo", "redo")
        for entry in index.get(stack_name, [])
        if isinstance(entry, dict) and isinstance(entry.get("snapshot_file"), str)
    }


def _trim_index(directory: Path, index: dict):
    for stack_name in ("undo", "redo"):
        index[stack_name] = index[stack_name][-MAX_HISTORY:]
    _, snapshots, _ = _paths(directory)
    while True:
        entries = [
            (entry.get("at", ""), stack_name, i, entry)
            for stack_name in ("undo", "redo")
            for i, entry in enumerate(index[stack_name])
        ]
        total = 0
        for _, _, _, entry in entries:
            file = snapshots / entry["snapshot_file"]
            if file.is_file() and not file.is_symlink():
                total += file.stat().st_size
        if total <= MAX_HISTORY_BYTES or not entries:
            break
        _, stack_name, index_to_remove, _ = min(entries, key=lambda item: str(item[0]))
        index[stack_name].pop(index_to_remove)


def _gc_snapshots(directory: Path):
    _, snapshots, index_path = _paths(directory)
    if index_path.exists():
        index = pilot.load_json(index_path, maximum=4 * 1024 * 1024)
        retained = _referenced(index)
    else:
        retained = set()
    for item in snapshots.iterdir():
        if (item.is_file() and not item.is_symlink()
                and SNAPSHOT_NAME.fullmatch(item.name) and item.name not in retained):
            item.unlink(missing_ok=True)


def record_before_edit(directory: Path, previous_state: dict, entry: dict):
    """Persist the old state before edit save; caller holds the project lock.

    Returns user-visible history counters and a rollback token. The caller must
    invoke rollback_record if project.json fails to save, otherwise finalize_record.
    """
    index_path, index = _read_index(directory)
    previous_index = index_path.read_bytes() if index_path.exists() else None
    snapshot_file = _write_snapshot(directory, previous_state)
    try:
        index["undo"] = index["undo"] + [_entry(snapshot_file, entry)]
        index["redo"] = []
        _trim_index(directory, index)
        pilot.save_json(index_path, index)
    except BaseException:
        (index_path.parent / SNAPSHOT_DIR / snapshot_file).unlink(missing_ok=True)
        raise
    return ({
        "undo_count": len(index["undo"]),
        "redo_count": len(index["redo"]),
        "latest_revision": index["undo"][-1]["revision"] if index["undo"] else None,
    }, {"previous_index": previous_index, "created_snapshot": snapshot_file})


def rollback_record(directory: Path, token: dict):
    index_path, _ = _read_index(directory)
    previous = token.get("previous_index")
    if previous is None:
        index_path.unlink(missing_ok=True)
    else:
        _atomic_write(index_path, previous)
    filename = token.get("created_snapshot")
    if isinstance(filename, str) and SNAPSHOT_NAME.fullmatch(filename):
        (index_path.parent / SNAPSHOT_DIR / filename).unlink(missing_ok=True)


def finalize_record(directory: Path):
    # Garbage collection must not make a committed project edit appear to have
    # failed: the project state and history index are already durable.
    try:
        _gc_snapshots(directory)
    except (OSError, ValueError):
        LOG.warning("history snapshot cleanup deferred", exc_info=True)


def _safe_restore(snapshot: dict, current: dict, directory: Path) -> dict:
    restored = json.loads(json.dumps(snapshot["state"], ensure_ascii=False, allow_nan=False))
    transcript_rows = snapshot.get("transcript_segments")
    if transcript_rows is not None:
        # Transcript revisions are immutable. Materialize a fresh file instead
        # of reviving a filename that normal edit housekeeping may have deleted.
        restored["transcript_file"] = pilot.store_segments(directory, transcript_rows)
    # A historical snapshot restores editorial state only. Never resurrect
    # rendered output hashes, QC, approvals or caption-review attestations.
    for clip in restored.get("candidates", []):
        if not isinstance(clip, dict):
            continue
        clip.setdefault("remove_ranges", [])
        clip.setdefault("punch_ins", [])
        clip["rendered"] = False
        clip["bundle"] = None
        clip["hashes"] = {}
        clip["qc"] = None
        clip["approval"] = None
        clip["review"] = "pending"
        clip.pop("render", None)
        clip.pop("render_error", None)
    restored["caption_reviews"] = []
    restored["history"] = dict(current.get("history") or {})
    restored["status"] = "review" if restored.get("ranked") else restored.get("status", "queued")
    restored["stage"] = "review" if restored.get("ranked") else restored.get("stage", "ranking")
    restored["progress"] = 100 if restored.get("ranked") else restored.get("progress", 0)
    restored["error"] = None
    restored["updated_at"] = pilot.now()
    return restored


def restore(root, project_id: str, direction: str, *, expected_revision: str) -> dict:
    if direction not in ("undo", "redo"):
        raise ValueError("History direction must be undo or redo.")
    if (not isinstance(expected_revision, str) or len(expected_revision) != 64
            or any(char not in "0123456789abcdef" for char in expected_revision)):
        raise ValueError("A current project revision token is required.")
    directory = pilot.project_dir(root, project_id)
    with pilot.lock(directory, ".worker"):
        current = pilot.load_json(directory / pilot.PROJECT_FILE)
        actual = project_revision(current)
        if actual != expected_revision:
            raise ValueError("Project changed since history inspection. Refresh before undo or redo.")
        index_path, index = _read_index(directory)
        source = index[direction]
        destination = index["redo" if direction == "undo" else "undo"]
        if not source:
            raise ValueError(f"Nothing to {direction}.")
        entry = source[-1]
        snapshot = _load_snapshot(directory, entry["snapshot_file"], project_id)
        current_snapshot_file = _write_snapshot(directory, current)
        previous_index = index_path.read_bytes() if index_path.exists() else None
        source.pop()
        destination.append(_entry(current_snapshot_file, {
            "at": pilot.now(), "candidate": entry.get("candidate"),
            "fields": entry.get("fields", []),
        }))
        _trim_index(directory, index)
        restored = _safe_restore(snapshot, current, directory)
        restored_transcript = restored.get("transcript_file")
        if restored_transcript == current.get("transcript_file"):
            restored_transcript = None
        restored["history"] = {
            "undo_count": len(index["undo"]),
            "redo_count": len(index["redo"]),
            "latest_revision": entry.get("revision"),
        }
        try:
            pilot.save_json(index_path, index)
            pilot.save_state(directory, restored)
        except BaseException:
            if previous_index is None:
                index_path.unlink(missing_ok=True)
            else:
                _atomic_write(index_path, previous_index)
            (index_path.parent / SNAPSHOT_DIR / current_snapshot_file).unlink(missing_ok=True)
            if (isinstance(restored_transcript, str)
                    and re.fullmatch(r"transcript-[a-f0-9]{32}\.json", restored_transcript)):
                (directory / restored_transcript).unlink(missing_ok=True)
            raise
        pilot.housekeep(directory, restored)
        finalize_record(directory)
        return {
            "project": pilot.get_project(root, project_id),
            "direction": direction,
            "undo_count": len(index["undo"]),
            "redo_count": len(index["redo"]),
            "revision": project_revision(pilot.load_json(directory / pilot.PROJECT_FILE)),
            "invalidated_render_count": len(current.get("candidates", [])),
            "note": "Editorial state restored. Renders, approvals, caption reviews and QC were invalidated; review and render again.",
        }


def summary(root, project_id: str) -> dict:
    directory = pilot.project_dir(root, project_id)
    with pilot.lock(directory, ".worker"):
        state = pilot.load_json(directory / pilot.PROJECT_FILE)
        _, index = _read_index(directory)
        latest = index["undo"][-1] if index["undo"] else None
        return {
            "project_id": project_id,
            "revision": project_revision(state),
            "undo_count": len(index["undo"]),
            "redo_count": len(index["redo"]),
            "latest_undo": {
                key: latest.get(key) for key in ("revision", "at", "candidate", "fields")
            } if latest else None,
            "maximum_depth": MAX_HISTORY,
            "storage": "private_compressed_local_project",
            "media_included": False,
            "maximum_history_bytes": MAX_HISTORY_BYTES,
        }
