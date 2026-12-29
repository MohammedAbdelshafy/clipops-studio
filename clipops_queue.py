"""Batch queue with resume (enhancement 6).

Persistent JSON state, atomic writes, pause/resume, retry-failed-only,
skip-finished. Optional parallel workers with a sane cap (default 2,
hard cap 4) -- encodes are CPU/GPU bound; more workers usually slow
every job and can lower quality via thermal throttling on laptops.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
from pathlib import Path
import threading
import time

LOG = logging.getLogger("clipops.queue")
MAX_WORKERS = 4
STATUSES = ("pending", "running", "done", "failed", "paused")


class BatchQueue:
    def __init__(self, state_path, *, workers=2):
        self.path = Path(state_path)
        self.workers = max(1, min(int(workers), MAX_WORKERS))
        self._lock = threading.Lock()
        self.state = self._load()

    def _load(self):
        if self.path.is_file():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            # Crash recovery: a job left "running" never finished -> retryable.
            for job in data.get("jobs", []):
                if job.get("status") == "running":
                    job["status"] = "failed"
                    job["error"] = "interrupted (recovered on restart)"
            return data
        return {"jobs": [], "paused": False}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, job_id, payload):
        with self._lock:
            if any(j["id"] == job_id for j in self.state["jobs"]):
                raise ValueError(f"duplicate job id {job_id!r}")
            self.state["jobs"].append({"id": job_id, "payload": payload,
                                        "status": "pending", "attempts": 0,
                                        "error": None})
            self._save()

    def pause(self):
        with self._lock:
            self.state["paused"] = True
            self._save()

    def resume(self):
        with self._lock:
            self.state["paused"] = False
            self._save()

    def retry_failed(self):
        with self._lock:
            count = 0
            for job in self.state["jobs"]:
                if job["status"] == "failed":
                    job["status"] = "pending"
                    job["error"] = None
                    count += 1
            self._save()
            return count

    def summary(self):
        counts = {s: 0 for s in STATUSES}
        for job in self.state["jobs"]:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        return {**counts, "paused": self.state["paused"], "workers": self.workers}

    def run(self, handler):
        """Run pending jobs (skipping done). handler(payload) -> result.
        Returns timing + counts. Respects pause between jobs."""
        started = time.perf_counter()
        with self._lock:
            todo = [j for j in self.state["jobs"] if j["status"] == "pending"]
        def work(job):
            if self.state["paused"]:
                return "paused"
            with self._lock:
                job["status"] = "running"
                job["attempts"] += 1
                self._save()
            try:
                handler(job["payload"])
            except Exception as exc:
                with self._lock:
                    job["status"] = "failed"
                    job["error"] = str(exc)[:500]
                    self._save()
                LOG.warning("queue job %s failed: %s", job["id"], exc)
                return "failed"
            with self._lock:
                job["status"] = "done"
                job["error"] = None
                self._save()
            return "done"
        if self.workers == 1 or len(todo) <= 1:
            results = [work(j) for j in todo]
        else:
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                results = list(pool.map(work, todo))
        return {"ran": len(results), "done": results.count("done"),
                "failed": results.count("failed"),
                "paused_skipped": results.count("paused"),
                "seconds": round(time.perf_counter() - started, 3),
                "summary": self.summary()}
