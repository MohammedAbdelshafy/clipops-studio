"""Render cache (enhancement 10): content-hash inputs, skip unchanged
scene renders. Hashing streams files in chunks and checks files in
parallel (bounded) so cache checks stay fast on large media."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import logging
import os
from pathlib import Path
import time

LOG = logging.getLogger("clipops.cache")


def hash_file(path, *, chunk=1024 * 1024):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def scene_key(inputs, settings):
    """inputs: file paths; settings: JSON-able dict. Parallel hashing."""
    paths = [Path(p) for p in inputs]
    if len(paths) > 1:
        with ThreadPoolExecutor(max_workers=min(4, len(paths))) as pool:
            hashes = list(pool.map(hash_file, paths))
    else:
        hashes = [hash_file(p) for p in paths]
    payload = json.dumps({"files": hashes, "settings": settings},
                         sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


class RenderCache:
    def __init__(self, directory):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.dir / "cache-index.json"
        self.index = (json.loads(self.index_path.read_text(encoding="utf-8"))
                      if self.index_path.is_file() else {})

    def _save(self):
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.index, indent=2), encoding="utf-8")
        os.replace(tmp, self.index_path)

    def lookup(self, key):
        entry = self.index.get(key)
        if entry and Path(entry["output"]).is_file():
            LOG.info("render_cache hit key=%s", key[:12])
            return Path(entry["output"])
        return None

    def store(self, key, output):
        self.index[key] = {"output": str(output), "stored_at": time.time()}
        self._save()

    def get_or_render(self, inputs, settings, output, render_fn):
        """Returns (output_path, cache_hit, seconds)."""
        started = time.perf_counter()
        key = scene_key(inputs, settings)
        hit = self.lookup(key)
        if hit is not None:
            return hit, True, round(time.perf_counter() - started, 3)
        render_fn(Path(output))
        self.store(key, output)
        return Path(output), False, round(time.perf_counter() - started, 3)
