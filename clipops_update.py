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


def _optional_git(repo, *args):
    try:
        return _git(repo, *args)
    except RuntimeError:
        return None


def check_update(repo, *, branch=None, fetch=True):
    branch = branch or _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    local = _git(repo, "rev-parse", "HEAD")
    dirty = bool(_git(repo, "status", "--porcelain"))

    fetch_error = None
    if fetch:
        try:
            _git(repo, "fetch", "--quiet", "origin", branch)
        except RuntimeError as exc:
            fetch_error = str(exc)

    remote = _optional_git(repo, "rev-parse", "--verify",
                           f"refs/remotes/origin/{branch}")
    if remote is None:
        reason = (fetch_error or "No matching origin tracking reference exists.")
        lowered = reason.lower()
        tracking_status = ("not_published" if
                           "couldn't find remote ref" in lowered or
                           "could not find remote ref" in lowered or
                           "no matching origin tracking" in lowered
                           else "upstream_unavailable")
        return {
            "branch": branch, "local": local, "remote": None,
            "behind": None, "ahead": None, "dirty": dirty,
            "update_available": None, "suggestion":
                "Publish this local branch or select a branch with an origin tracking reference before comparing updates.",
            "tracking_status": tracking_status,
            "tracking_note": reason[-300:],
            "action_taken": "none (report only)",
        }

    if fetch_error:
        return {
            "branch": branch, "local": local, "remote": remote,
            "behind": None, "ahead": None, "dirty": dirty,
            "update_available": None, "suggestion":
                "The last known remote reference is shown; retry the read-only fetch before deciding whether an update is available.",
            "tracking_status": "fetch_failed",
            "tracking_note": fetch_error[-300:],
            "action_taken": "none (report only)",
        }

    behind = int(_git(repo, "rev-list", "--count", f"HEAD..{remote}"))
    ahead = int(_git(repo, "rev-list", "--count", f"{remote}..HEAD"))
    suggestion = None
    if behind and not ahead and not dirty:
        suggestion = f"git pull --ff-only origin {branch}"
    elif behind:
        suggestion = ("review manually: local changes/commits exist; "
                      "no automatic update is safe")
    return {"branch": branch, "local": local, "remote": remote,
            "behind": behind, "ahead": ahead, "dirty": dirty,
            "update_available": behind > 0, "suggestion": suggestion,
            "tracking_status": "tracked",
            "tracking_note": None,
            "action_taken": "none (report only)"}
