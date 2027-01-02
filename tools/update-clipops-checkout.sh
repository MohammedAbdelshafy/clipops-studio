#!/usr/bin/env bash
# Safe fast-forward updater for the ClipOps source checkout.
# It never resets, stashes, cleans, or overwrites user files.
set -euo pipefail
EXPECTED_BRANCH="${1:-$(git branch --show-current)}"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
if ! git rev-parse --show-toplevel >/dev/null 2>&1; then
  echo "Not a Git checkout." >&2; exit 2
fi
REMOTE="$(git remote get-url origin)"
case "$REMOTE" in
  https://github.com/MohammedAbdelshafy/clipops-studio|https://github.com/MohammedAbdelshafy/clipops-studio.git|git@github.com:MohammedAbdelshafy/clipops-studio.git) ;;
  *) echo "Unexpected origin: $REMOTE" >&2; exit 2 ;;
esac
CURRENT="$(git branch --show-current)"
if [[ "$CURRENT" != "$EXPECTED_BRANCH" ]]; then
  echo "Current branch is '$CURRENT', expected '$EXPECTED_BRANCH'. No update." >&2
  exit 2
fi
if [[ -n "$(git status --porcelain=v1 --untracked-files=all)" ]]; then
  echo "Working tree is not clean. Preserve local work; no stash/reset/clean was run." >&2
  exit 2
fi
git fetch --no-tags origin "refs/heads/$EXPECTED_BRANCH:refs/remotes/origin/$EXPECTED_BRANCH"
LOCAL="$(git rev-parse HEAD)"
REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$EXPECTED_BRANCH")"
if [[ "$LOCAL" == "$REMOTE_SHA" ]]; then
  echo "Already current: $LOCAL"
  exit 0
fi
if ! git merge-base --is-ancestor "$LOCAL" "$REMOTE_SHA"; then
  echo "Branch histories diverged. Refusing to rewrite history." >&2
  exit 2
fi
BACKUP="backup/clipops-before-update-$(date +%Y%m%d-%H%M%S)"
git branch "$BACKUP" "$LOCAL"
git merge --ff-only --no-overwrite-ignore "$REMOTE_SHA"
echo "Updated to $REMOTE_SHA. Previous revision preserved as $BACKUP."
