#!/usr/bin/env bash
# Safe startup wrapper: fast-forward the shared app branch when the checkout is clean,
# then launch the normal offline-first Studio. Never reset/stash/clean local work.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$ROOT"
BRANCH="${CLIPOPS_UPDATE_BRANCH:-feature/beat-storyboard-cache-20261231}"
AUTO="${CLIPOPS_AUTO_UPDATE:-1}"
if [[ "$AUTO" == "1" ]]; then
  if [[ -f .git || -d .git ]]; then
    echo "Checking ClipOps updates on '$BRANCH'..."
    if bash tools/update-clipops-checkout.sh "$BRANCH"; then
      echo "ClipOps source checkout is current."
    else
      code=$?
      echo "Automatic update skipped (exit $code). No local changes were reset or discarded."
      echo "Resolve the reported checkout/network issue, or set CLIPOPS_AUTO_UPDATE=0 to launch this local revision."
    fi
  else
    echo "No Git checkout detected; launching the bundled ClipOps revision without an update."
  fi
else
  echo "Automatic source update disabled by CLIPOPS_AUTO_UPDATE=0."
fi
exec bash "$ROOT/START_CLIPOPS.sh" "$@"
