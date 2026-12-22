"""Autosave + crash recovery (enhancement 11). Atomic writes; recovery
file is only offered, never auto-applied over newer saved state."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import threading
import time

LOG = logging.getLogger("clipops.autosave")


class Autosaver:
    def __init__(self, directory, *, interval_seconds=30):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "autosave.json"
        self.interval = max(1, interval_seconds)
        self._timer = None
        self._pending = None
        self._lock = threading.Lock()

    def save_now(self, state):
        payload = {"saved_at": time.time(), "state": state}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)
        LOG.info("autosaved %d bytes", self.path.stat().st_size)
        return self.path

    def schedule(self, state):
        """Debounced autosave: coalesces rapid edits into one write."""
        with self._lock:
            self._pending = state
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(self.interval, self._flush)
            self._timer.daemon = True
            self._timer.start()

    def _flush(self):
        with self._lock:
            state, self._pending = self._pending, None
            self._timer = None
        if state is not None and self.dir.is_dir():
            try:
                self.save_now(state)
            except OSError:
                # Project removal or a transient disk issue must not resurrect
                # deleted folders or crash the request-handling thread.
                LOG.warning("autosave skipped: recovery folder is unavailable", exc_info=True)

    def cancel(self):
        """Cancel pending debounced work during an explicit project deletion."""
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            self._pending = None

    def recovery_candidate(self, *, newer_than=0):
        """Return autosaved state if it exists and is newer than the last
        explicit save timestamp; caller decides whether to restore."""
        if not self.path.is_file():
            return None
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            LOG.warning("autosave file corrupt; ignoring")
            return None
        if payload.get("saved_at", 0) <= newer_than:
            return None
        return payload

    def clear(self):
        self.path.unlink(missing_ok=True)
