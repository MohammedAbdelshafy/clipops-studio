#!/usr/bin/env bash
# Install/verify the pinned ClipOps local model using Ollama on loopback only.
set -euo pipefail
MODEL="${CLIPOPS_LOCAL_MODEL:-qwen3.5:4b}"
MAX_MODEL_GB="${CLIPOPS_MAX_MODEL_GB:-30}"
if ! command -v ollama >/dev/null 2>&1; then
  if ! command -v brew >/dev/null 2>&1; then
    echo "Install Homebrew and Ollama first: https://ollama.com/download/mac" >&2
    exit 2
  fi
  brew install ollama
fi
export OLLAMA_HOST="127.0.0.1:11434"
tags="$(curl --fail --silent --show-error --max-time 3 http://127.0.0.1:11434/api/tags 2>/dev/null || true)"
if [[ -z "$tags" ]]; then
  echo "Starting Ollama on loopback only..."
  (OLLAMA_HOST="$OLLAMA_HOST" ollama serve >/dev/null 2>&1 &) 
  for _ in {1..30}; do
    sleep 2
    tags="$(curl --fail --silent --show-error --max-time 3 http://127.0.0.1:11434/api/tags 2>/dev/null || true)"
    [[ -n "$tags" ]] && break
  done
fi
if [[ -z "$tags" ]]; then
  echo "Ollama did not become available on 127.0.0.1:11434." >&2
  exit 2
fi
if ! printf '%s' "$tags" | grep -Fq "\"name\":\"$MODEL\""; then
  echo "Downloading $MODEL..."
  ollama pull "$MODEL"
fi
python3 - "$MODEL" "$MAX_MODEL_GB" <<'PY'
import json, sys, urllib.request
model, limit_gb = sys.argv[1], float(sys.argv[2])
with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
    data=json.load(r)
matches=[m for m in data.get("models",[]) if m.get("name")==model or m.get("model")==model]
if not matches:
    raise SystemExit(f"Model {model} is not installed.")
size=int(matches[0].get("size") or 0)
if size <= 0 or size > limit_gb * 1024**3:
    raise SystemExit(f"Model size {size} violates {limit_gb} GB cap.")
print(f"Local AI ready: {matches[0].get('name')} ({size/1024**3:.2f} GB).")
PY
echo "Endpoint: http://127.0.0.1:11434 (loopback only). No source media was uploaded."
