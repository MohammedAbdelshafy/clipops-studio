#!/usr/bin/env bash
# One-time macOS setup for ClipOps Studio. Does not migrate or overwrite projects.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This installer is for macOS only." >&2; exit 2
fi
if ! command -v brew >/dev/null 2>&1; then
  echo "Install Homebrew first: https://brew.sh" >&2; exit 2
fi
for pkg in python@3.12 ffmpeg fontconfig; do
  if ! brew list --versions "$pkg" >/dev/null 2>&1; then
    brew install "$pkg"
  fi
done
PYTHON="$(brew --prefix python@3.12)/bin/python3.12"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3.12 || true)"
fi
if [[ -z "$PYTHON" || ! -x "$PYTHON" ]]; then
  echo "Python 3.12 was not found after Homebrew setup." >&2; exit 2
fi
if [[ ! -x .venv/bin/python ]]; then
  "$PYTHON" -m venv .venv
fi
.venv/bin/python -m pip install --disable-pip-version-check -r requirements-pilot.txt
PRIVATE_ROOT="${CLIPOPS_PRIVATE_ROOT:-$HOME/ClipOps-private}"
mkdir -p "$PRIVATE_ROOT"
chmod 700 "$PRIVATE_ROOT"
echo "ClipOps dependencies installed."
echo "Private projects will remain in: $PRIVATE_ROOT"
echo "Start Studio with: bash START_CLIPOPS.sh"
echo "Optional offline AI: bash tools/install-local-ai-macos.sh"
