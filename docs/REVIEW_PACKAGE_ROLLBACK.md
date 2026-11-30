# Side-by-side desktop review and rollback

This ZIP is a source review build, not an installed or Windows-qualified release. Keep the existing installation and project data unchanged. The archive's `BUILD_MANIFEST.json` records the source commit and per-file SHA-256 hashes; compare the archive hash with the supplied receipt before extracting it.

1. Close the existing Studio server. Extract the ZIP into a **new, empty** folder, separate from the existing application. Do not overwrite its checkout or files.
2. In WSL2 Ubuntu, open a terminal in the extracted `ClipOps-Studio-TEST` folder. Use a separate private workspace, then start the review copy:

   ```bash
   export CLIPOPS_PRIVATE_ROOT="$HOME/ClipOps-review-private"
   bash ./START_CLIPOPS.sh
   ```

   The first launch requires Python 3.11+, FFmpeg/FFprobe, Fontconfig and the fonts listed in `PILOT.md`. It creates a virtual environment in the extracted copy and may install the pinned Python requirements if Pillow is absent; a previously prepared environment or package cache is needed without network access. The review workspace must be different from the existing Studio workspace. Only use synthetic or authorized footage.
3. Review the loopback application at `http://127.0.0.1:8765`. This copy and its project root remain independent from the previous installation. The package does not run the Git checkout updater.
4. To roll back, stop the review server with Ctrl+C, close that terminal, and launch the original installation using its original launcher and private project root. Preserve the review folder and its separate project root if they contain edits or media you need; do not copy project data between versions until compatibility has been checked.

Windows, WSL2 on the target laptop, and hardware encoders require their own acceptance checks. Do not treat a Linux VM test as proof that those checks passed.
