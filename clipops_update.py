"""Update checker (enhancement 12): report only. Never pulls, resets, or
merges. Suggests a safe fast-forward command for a human to run."""
from __future__ import annotations

import subprocess


def _git(repo, *args, timeout=20):
    result = subprocess.run(["git", "-C", str(repo), *args],
                            capture_output=True, text=True, timeout=timeout,
                            stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-300:] or "git failed")
    return result.stdout.strip()


def check_update(repo, *, branch=None, fetch=True):
    branch = branch or _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if fetch:
        _git(repo, "fetch", "--quiet", "origin", branch)
    local = _git(repo, "rev-parse", "HEAD")
    remote = _git(repo, "rev-parse", f"origin/{branch}")
    behind = int(_git(repo, "rev-list", "--count", f"HEAD..origin/{branch}"))
    ahead = int(_git(repo, "rev-list", "--count", f"origin/{branch}..HEAD"))
    dirty = bool(_git(repo, "status", "--porcelain"))
    suggestion = None
    if behind and not ahead and not dirty:
        suggestion = f"git pull --ff-only origin {branch}"
    elif behind:
        suggestion = ("review manually: local changes/commits exist; "
                      "no automatic update is safe")
    return {"branch": branch, "local": local, "remote": remote,
            "behind": behind, "ahead": ahead, "dirty": dirty,
            "update_available": behind > 0, "suggestion": suggestion,
            "action_taken": "none (report only)"}
