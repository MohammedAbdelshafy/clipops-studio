"""Extras: config file support + structured logging with timing.

Config precedence: defaults < clipops.json < environment (CLIPOPS_*).
Unknown keys are rejected so typos never silently change quality/speed.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import time
from contextlib import contextmanager

DEFAULTS = {
    "preset": "reels",
    "profile": "final",          # quality-first default
    "encoder": "auto",
    "queue_workers": 2,
    "autosave_seconds": 30,
    "log_level": "INFO",
}
_ENV = {"CLIPOPS_PRESET": "preset", "CLIPOPS_PROFILE": "profile",
        "CLIPOPS_ENCODER": "encoder", "CLIPOPS_QUEUE_WORKERS": "queue_workers"}


def load_config(path=None, *, env=None):
    config = dict(DEFAULTS)
    path = Path(path) if path else Path("clipops.json")
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        unknown = set(data) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"unknown config keys: {sorted(unknown)}")
        config.update(data)
    env = os.environ if env is None else env
    for var, key in _ENV.items():
        if var in env:
            config[key] = env[var]
    config["queue_workers"] = max(1, min(int(config["queue_workers"]), 4))
    if config["profile"] not in ("final", "preview"):
        raise ValueError("profile must be final or preview")
    return config


def setup_logging(log_file=None, level="INFO"):
    """Console + optional file log. Idempotent."""
    logger = logging.getLogger("clipops")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not any(getattr(h, "_clipops", False) for h in logger.handlers):
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        console._clipops = True
        logger.addHandler(console)
        if log_file:
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setFormatter(fmt)
            file_handler._clipops = True
            logger.addHandler(file_handler)
    return logger


@contextmanager
def timed(step, logger=None):
    """Timing log for key steps: `with timed('caption_qc'): ...`"""
    logger = logger or logging.getLogger("clipops.timing")
    started = time.perf_counter()
    try:
        yield
    finally:
        logger.info("timing step=%s seconds=%.3f", step,
                    time.perf_counter() - started)
