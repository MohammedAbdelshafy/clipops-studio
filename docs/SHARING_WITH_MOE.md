# Sharing ClipOps with Moe (Windows + macOS)

## What is shared

The Git repository is the source of truth for application code, features, tests, skills and installation scripts. Each computer keeps its own private project root, source footage, references, proxies, exports, render caches, local model files and analytics inbox.

Do not sync or commit project media, credentials, model weights, analytics exports, browser profiles or the private project root.

## Moe's Mac — first setup

1. Obtain access to the ClipOps Git repository. The repository owner must grant GitHub access if it is private.
2. Clone the shared repository and check out the same feature branch:

```bash
git clone <authorized-repository-url> clipops-studio
cd clipops-studio
git checkout feature/beat-storyboard-cache-20261231
bash tools/install-clipops-macos.sh
bash START_CLIPOPS_AUTOUPDATE.sh
```

3. Optional local AI:

```bash
bash tools/install-local-ai-macos.sh
```

4. Studio runs locally at http://127.0.0.1:8765. Keep the terminal open while the review desk is in use.

## Keeping both computers current

When Moe (or you) starts Studio with `bash START_CLIPOPS_AUTOUPDATE.sh`, the wrapper checks the shared branch first and fast-forwards automatically when the checkout is clean. The Windows WSL launcher now uses the same wrapper.

The updater verifies repository origin and branch, fetches only the configured feature branch, preserves the previous commit as a backup branch and applies a fast-forward only. It refuses to reset, stash, clean or overwrite local changes. If there are local source changes, untracked files, a network failure or a branch divergence, it prints that the update was skipped and launches the local revision without discarding anything. Set `CLIPOPS_AUTO_UPDATE=0` to disable the startup check.

The updater shares application code only; it is not a project/media synchronizer. The private footage, render caches, reports and model weights stay on each machine.

## Version parity

Use the same tested Git commit on both computers. Run Studio health checks and the browser smoke on each platform before treating a new feature as qualified. A green Linux GitHub Actions run does not prove macOS codecs, fonts, Python wheels, hardware acceleration or native Windows performance.

## Important boundary

Moe receives the latest application code only after it is pushed to the shared repository and his GitHub account has access. This change does not create a GitHub collaborator invitation or a shared media store automatically. Do not upload private source videos just to update the app.