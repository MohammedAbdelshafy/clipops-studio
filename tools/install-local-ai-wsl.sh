#!/usr/bin/env bash
# Install/verify Ollama inside the same WSL distribution that runs ClipOps.
# Ollama binds only to Linux loopback; no Windows host exposure is required.
set -euo pipefail
MODEL="${CLIPOPS_LOCAL_MODEL:-qwen3.5:4b}"
MAX_GIB="${CLIPOPS_MAX_MODEL_GIB:-30}"
export OLLAMA_HOST="127.0.0.1:11434"
if ! command -v curl >/dev/null 2>&1; then
  echo "curl is required. On Ubuntu: sudo apt-get update && sudo apt-get install -y curl" >&2
  exit 2
fi
if ! command -v ollama >/dev/null 2>&1; then
  echo "Installing Ollama inside WSL..."
  curl --fail --silent --show-error --location https://ollama.com/install.sh | sh
fi
api_ready() {
  curl --fail --silent --show-error --max-time 2 \
    http://127.0.0.1:11434/api/tags >/dev/null 2>&1
}
if ! api_ready; then
  if command -v systemctl >/dev/null 2>&1 && systemctl is-system-running >/dev/null 2>&1; then
    sudo systemctl start ollama || true
  fi
fi
if ! api_ready; then
  mkdir -p "$HOME/.local/state/ollama"
  (OLLAMA_HOST="$OLLAMA_HOST" nohup ollama serve \
    >>"$HOME/.local/state/ollama/ollama.log" 2>&1 </dev/null &)
  for _ in {1..30}; do
    sleep 2
    api_ready && break
  done
fi
if ! api_ready; then
  echo "Ollama did not start on WSL loopback 127.0.0.1:11434. Check ~/.local/state/ollama/ollama.log." >&2
  exit 2
fi
echo "Downloading or verifying $MODEL inside WSL..."
ollama pull "$MODEL"
python3 - "$MODEL" "$MAX_GIB" <<'PY'
import json, sys, urllib.request
model, max_gib = sys.argv[1], float(sys.argv[2])
with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
    payload = json.load(response)
matches = [item for item in payload.get("models", [])
           if item.get("name") == model or item.get("model") == model]
if not matches:
    raise SystemExit(f"Model {model} was not found after download.")
size = int(matches[0].get("size") or 0)
if size <= 0 or size > max_gib * 1024**3:
    raise SystemExit(f"Model size {size} bytes exceeds the {max_gib} GiB limit.")
print(f"Local AI ready in WSL: {matches[0].get('name')} ({size/1024**3:.2f} GiB).")
PY
echo "Endpoint: $OLLAMA_HOST (Linux loopback only)."
echo "Model storage is separate from native Windows Ollama and remains within the configured cap."
