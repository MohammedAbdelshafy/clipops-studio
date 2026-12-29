#!/usr/bin/env bash
# Start the offline ClipOps Studio pilot. No cloud credentials are loaded.
# Usage: bash START_CLIPOPS.sh [--check]   (--check = health check only)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
umask 077
export CLIPOPS_ALLOW_PUBLISH=0
unset POSTIZ_API_KEY GEMINI_API_KEY GOOGLE_API_KEY || true

# Python selection: explicit override, then Homebrew 3.12/3.11 (Apple
# Silicon /opt/homebrew, Intel /usr/local), then PATH. Avoids Apple's old
# system python3 on macOS without a manual PATH workaround.
pick_python() {
  local candidate
  for candidate in \
    "${CLIPOPS_PYTHON:-}" \
    /opt/homebrew/opt/python@3.12/bin/python3.12 \
    /opt/homebrew/opt/python@3.11/bin/python3.11 \
    /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
    /usr/local/opt/python@3.12/bin/python3.12 \
    /usr/local/opt/python@3.11/bin/python3.11 \
    /usr/local/bin/python3.12 /usr/local/bin/python3.11 \
    python3.12 python3.11 python3; do
    [ -n "$candidate" ] || continue
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        command -v "$candidate"
        return 0
      fi
    fi
  done
  return 1
}
if ! PYTHON="$(pick_python)"; then
  echo "ClipOps Studio requires Python 3.11 or newer; none found." >&2
  echo "macOS:  brew install python@3.12 ffmpeg fontconfig" >&2
  echo "Ubuntu: sudo apt-get install python3 python3-venv python3-pip ffmpeg fontconfig fonts-dejavu-core fonts-liberation" >&2
  exit 2
fi
echo "Using Python: $PYTHON"

for tool in ffmpeg ffprobe; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Missing $tool. macOS: brew install ffmpeg / Ubuntu: sudo apt-get install ffmpeg" >&2
    exit 2
  fi
done
# fc-match optional: caption fonts fall back explicitly (logged), never silent.
command -v fc-match >/dev/null 2>&1 || echo "Note: fc-match not found; logged caption-font fallback will be used."

if [ "${1:-}" = "--check" ]; then
  exec "$PYTHON" clipops_health.py
fi

if [ -x .venv/bin/python ] && ! .venv/bin/python -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
  echo "Existing .venv uses an old Python; recreating it..."
  rm -rf .venv
fi
if [ ! -x .venv/bin/python ]; then
  "$PYTHON" -m venv .venv
fi
if ! .venv/bin/python -c 'import PIL' >/dev/null 2>&1; then
  echo 'Installing the free, pinned caption-layout dependency...'
  .venv/bin/python -m pip install --disable-pip-version-check -r requirements-pilot.txt
fi
ROOT="${CLIPOPS_PRIVATE_ROOT:-$HOME/ClipOps-private}"
mkdir -p "$ROOT"
chmod 700 "$ROOT" || true
echo 'ClipOps Studio: http://127.0.0.1:8765'
echo 'Keep this terminal running; press Ctrl+C to stop.'
exec .venv/bin/python studio.py --root "$ROOT" --port 8765
