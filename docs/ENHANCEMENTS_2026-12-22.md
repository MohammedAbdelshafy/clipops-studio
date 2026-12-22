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

## Round 2 (same day, founder: "do all of these too")

All 18 are tested modules (`test_enhancements_round2.py`, incl. real
ffmpeg integration for audio QC, thumbnails, proxy, scene detection and
the estimator benchmark). Not yet wired into the studio UI.

| # | Enhancement | Module |
|---|---|---|
| 1 | Hook variants (5 ranked, rule-based offline) | `clipops_hooks.py` |
| 2 | B-roll/cutaway suggestions (dead air, talking-head) | `clipops_broll.py` |
| 3 | Silence + filler tighten proposals (EN + Arabic fillers) | `clipops_tighten.py` |
| 4 | Loudness/audio QC (ffmpeg loudnorm, pass/fail, reported skips) | `clipops_audio_qc.py` |
| 5 | Thumbnail A/B pack (3 frames + headlines + platform sizes) | `clipops_thumbnails.py` |
| 6 | Posting pack (title/description/tags/comments/window guidance) | `clipops_posting.py` |
| 7 | Transcript-based editing (delete words -> keep ranges) | `clipops_transcript_edit.py` |
| 8 | Scene detection + smart reframing crop math | `clipops_reframe.py` |
| 9 | Caption styles (karaoke/bold/minimal/Arabic RTL ASS) | `clipops_caption_styles.py` |
| 10 | Brand kit enforcement (logo safe-area, contrast, font, watermark) | `clipops_brand.py` |
| 11 | Proxy workflow (edit fast, final always from original) | `clipops_proxy.py` |
| 12 | Make 3 clips from long video (heuristic proposals + hooks) | `clipops_moments.py` |
| 13 | Client approval pack (static HTML, zero external calls) | `clipops_approval.py` |
| 14 | Render time/size estimator + local benchmark calibration | `clipops_estimator.py` |
| 15 | Watermarked preview vs clean final (final clean by default) | `clipops_watermark.py` |
| 16 | Backup/archive zip + SHA-256 manifest + verified restore | `clipops_archive.py` |
| 17 | Arabic/English bilingual captions + RTL checks | `clipops_bilingual.py` |
| 18 | Accessibility pack (SRT/VTT sidecars, transcript, QC report) | `clipops_accessibility.py` |

Quality/speed: proposals never edit destructively; previews/proxies are
labelled speed-first; finals stay clean and full-quality from the
original. Measured on the build VM: hooks ~4.7ms, ASS build (200 cues)
~0.8ms, bilingual merge (200 cues) ~4.3ms, moments (200 cues) ~315ms,
estimator benchmark ~1.2x realtime (1080x1920 veryfast). Heuristics
(hooks, moments, B-roll) and macOS/VideoToolbox remain unvalidated on
real client footage / a real Mac.

## Round 3 — UI wiring first (2026-12-22)

| # | Item | Where |
|---|---|---|
| 1 | Tools tab wiring 16 modules end-to-end (health, presets, caption QC, hooks, tighten, audio QC, thumbnails, posting, moments, B-roll, bilingual, accessibility, estimator, templates, queue, delivery-pack verify) with preset/profile pickers, progress state, plain-language results | `clipops_studio_tools.py`, `studio.py` `/api/tools/*` + `/api/projects/{id}/tools/*`, `studio/app.js` Tools tab |
| 2 | End-to-end demo: synthetic long video -> 3 proposals -> real 1080x1920 captioned render -> posting + delivery pack | `clipops_demo.py` (`python3 clipops_demo.py demo-out`) |
| 3 | Before/after proof page (synthetic-labelled, no client claims) | generated `proof.html` in demo output |
| 4 | Moe's Mac test kit: health + encoder probes (VideoToolbox on macOS) + test render -> report files to send back | `clipops_test_kit.py` |
| 5 | Client-understandable errors: what happened / what to do / what was saved; stack traces logged server-side only | `clipops_studio_tools.friendly_error`, `studio.py` |
| 6 | Keyboard shortcuts (Space, J/K, 1-6 tabs, Ctrl+Z caption undo, ? help) + caption undo stack | `studio/app.js` |
| 7 | Recent projects home: duplicate (approvals reset), archive/restore, updated times | library UI + `/duplicate`, `/archive` |
| 8 | Render progress + ETA range (measured progress x estimator, wide honest range) | `eta_for_project`, progress bar |
| 9 | Inline caption editor: style preview (bold/karaoke/minimal/Arabic RTL), caption QC gate before save | cue dialog |
| 10 | Export history recorded on delivery ZIP + one-click re-export with stored preset/clips | Export center, `/re-export`, `/api/export-history` |

Not UI-wired yet (still tested modules): transcript-edit, reframe,
caption-styles ASS generation, brand enforcement, proxy generation,
approval pack, watermark, archive/restore zip, autosave, render cache,
update checker, config/logging. macOS/Apple Silicon/VideoToolbox remain
unvalidated until Moe runs `python3 clipops_test_kit.py` on his Mac.
