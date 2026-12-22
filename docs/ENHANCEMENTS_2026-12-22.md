# ClipOps enhancements — 2026-12-22 (feature branch, not merged)

Quality-first defaults for final export, speed-first only for explicit
preview/draft. No silent quality downgrades: font fallback, preview
profile, and skipped thumbnails are logged/reported plainly.
**macOS / Apple Silicon behavior is unvalidated** — no real Mac was
available; Moe's test is the validation step.

| # | Enhancement | Module |
|---|---|---|
| 1 | macOS startup auto-picks Homebrew Python 3.11+ (`/opt/homebrew`, `/usr/local`), clear error otherwise | `START_CLIPOPS.sh` |
| 2 | Caption font fallback (DejaVu/Liberation → Helvetica/Arial), logged | `clipops_fonts.py`, wired into `pilot_edit._font_path` |
| 3 | Health check: Python, ffmpeg/ffprobe, font, port 8765, disk, Pillow | `clipops_health.py`, `START_CLIPOPS.sh --check` |
| 4 | Export presets Reels/TikTok/Shorts/Square/Landscape, loudness, safe areas, final vs preview CRF | `clipops_presets.py` |
| 5 | Caption QC: line length, chars/sec, safe-area overlap, WCAG contrast | `clipops_caption_qc.py` |
| 6 | Batch queue: persistent, pause/resume, retry-failed, skip-done, ≤4 workers | `clipops_queue.py` |
| 7 | Per-client JSON templates (validated) | `clipops_templates.py` |
| 8 | Delivery pack zip: videos, caption.txt, hashtags.txt, PNG thumbnail | `clipops_delivery_pack.py` |
| 9 | VideoToolbox encoder added beside NVENC/QSV/CPU (probe-gated, CPU default unchanged) | `pilot_edit.py` |
| 10 | Render cache: content-hash, parallel hashing, skip unchanged scenes | `clipops_cache.py` |
| 11 | Autosave (debounced, atomic) + recovery candidate, never auto-applied | `clipops_autosave.py` |
| 12 | Update checker: report-only, safe `--ff-only` suggestion, never pulls | `clipops_update.py` |
| + | Config file (`clipops.json` < `CLIPOPS_*` env), structured logging + `timed()` | `clipops_config.py` |
| + | Dry-run planning for delivery packs; stream-copy detection in presets | as above |

## Quality + speed defaults

- Final export: CRF 18 / x264 `slow`, Lanczos scale, loudnorm −14 LUFS
  (vertical/square) or −16 LUFS (landscape), true peak −1.0/−1.5 dBTP,
  AAC 192k, faststart. Preview: CRF 24 / `veryfast`, AAC 128k, and the
  report says "SPEED-FIRST preview: do not deliver".
- Hardware encoders stay opt-in and probe+benchmark gated (existing
  contract); `auto` still defaults to CPU. VideoToolbox quality `-q:v 65`
  (final) via `CLIPOPS_VT_QUALITY`, unvalidated on Mac.
- Speed: queue workers default 2 (hard cap 4), parallel cache hashing,
  cache hits skip renders, stream-copy detection avoids re-encode when
  geometry already matches, health check is PATH/version probes only.
- Tradeoff: final CRF 18/`slow` renders slower and larger than the
  previous CRF 20/`veryfast` CPU path — that path is unchanged in
  `pilot_edit`; presets are opt-in until adopted by the render pipeline.

## Try it (macOS, unvalidated)

```bash
brew install python@3.12 ffmpeg fontconfig
bash START_CLIPOPS.sh --check   # health check first
bash START_CLIPOPS.sh           # no PATH workaround needed
```
