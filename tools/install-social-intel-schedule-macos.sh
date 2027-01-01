#!/usr/bin/env bash
# Install a user LaunchAgent for daily local social-intelligence reports at 08:00.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
PYTHON="$ROOT/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  echo "ClipOps virtualenv is missing. Run tools/install-clipops-macos.sh first." >&2
  exit 2
fi
PRIVATE_ROOT="${CLIPOPS_PRIVATE_ROOT:-$HOME/ClipOps-private}"
LOG_DIR="$HOME/Library/Logs/ClipOps"
AGENT_DIR="$HOME/Library/LaunchAgents"
PLIST="$AGENT_DIR/com.clipops.social-intelligence.plist"
mkdir -p "$PRIVATE_ROOT" "$LOG_DIR" "$AGENT_DIR"
chmod 700 "$PRIVATE_ROOT"
xml_escape() {
  printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'
}
PY_XML="$(xml_escape "$PYTHON")"
SCRIPT_XML="$(xml_escape "$ROOT/clipops_social_intel.py")"
ROOT_XML="$(xml_escape "$PRIVATE_ROOT")"
OUT_XML="$(xml_escape "$LOG_DIR/social-intel.log")"
ERR_XML="$(xml_escape "$LOG_DIR/social-intel-error.log")"
TMP="$PLIST.tmp"
cat > "$TMP" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.clipops.social-intelligence</string>
<key>ProgramArguments</key><array>
<string>$PY_XML</string><string>$SCRIPT_XML</string><string>--root</string><string>$ROOT_XML</string>
</array>
<key>WorkingDirectory</key><string>$(xml_escape "$ROOT")</string>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>
<key>RunAtLoad</key><false/>
<key>StandardOutPath</key><string>$OUT_XML</string>
<key>StandardErrorPath</key><string>$ERR_XML</string>
<key>ProcessType</key><string>Background</string>
</dict></plist>
EOF
chmod 600 "$TMP"
plutil -lint "$TMP"
mv "$TMP" "$PLIST"
launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed daily ClipOps Social Intelligence at 08:00 local time."
echo "Reports: $PRIVATE_ROOT/.clipops-social-intel/reports"
echo "Logs: $LOG_DIR"
echo "Run once now with: .venv/bin/python clipops_social_intel.py --root '$PRIVATE_ROOT'"
