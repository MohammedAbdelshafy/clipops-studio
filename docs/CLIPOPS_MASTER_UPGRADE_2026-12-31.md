# ClipOps Studio — Master Upgrade Report (2026-12-31)

Branch: `feature/clipops-master-upgrade-20261231` (from remote tip `3f9e1c0` of
`feature/clipops-enhancements-20261222`; local checkout was 4 commits behind —
Round 4 had already wired the remaining 12 tools + Astra workflow).
Free-only, local-first, no merge, no deploy, no paid APIs, no media transmitted.

## A. Engineering audit
- Architecture: single-user loopback review desk. `pilot*.py` (intake,
  intelligence, edit/render, QC), `studio.py` + `studio/` UI, resumable
  uploads, ~37 `clipops_*.py` tool modules, 28 tools wired in Tools tab
  (29 after this upgrade), Android companion. Remotion = historical roadmap.
- Baseline verified 2026-12-31: **284 tests OK in 96.1s** (Dec 22 "262/262"
  superseded by Round 4). No `shell=True`/`eval`/hard-coded secrets found.
- Security audit: no Critical/High. Medium: FFmpeg input whitelists missing
  in tool modules; tools endpoint unbounded synchronous heavy work. Low:
  archive zip-bomb surface, symlink-following writes, update-check git fetch,
  temp dirs outside private root, `.gitignore` secret gaps.
- UX/render audit P0s: caption-undo could overwrite another project's
  transcript; encoder setting silently reset + VideoToolbox unreachable in UI;
  tool results leaked across projects; batch-queue/render-cache not wired to
  rendering (decorative); no render cancel.
- Arabic/scoring audit P0s: clip-scoped sidecars kept source-absolute times;
  ASS timestamp overflow (`0:00:60.00`); karaoke ASS broke Arabic shaping;
  SRT cue injection; no cue validation; moments confidence was
  relative-to-best (garbage = 1.0) with invented English hooks over Arabic.
- Performance: synthetic 10s 1080x1920 libx264 veryfast render = 8.46s wall on
  this 4-core VM (9.75 MB out). NVENC encoder listed but no GPU/libcuda here;
  QSV/VideoToolbox untestable here. No hardware speed claims made.

## B. Capability inventory
| Capability | Status | Used | Cost |
|---|---|---|---|
| Local Python/FFmpeg/Node | installed | yes | free |
| GitHub (git + token file) | available | push/PR | free |
| Skills search | no video/Playwright skill; nearest transcribe/translation/documents | inventory only | free |
| Figma connector | catalog/connected per context, not needed | no | — |
| Hugging Face / OpenRouter / Firecrawl | no connector found | no | would need setup; paid risk |
| Playwright/Chromium | NOT installed on this VM; CI installs playwright==1.57.0 | no (stdlib smoke instead) | free in CI |
| Competitive scan (web search) | OpusClip/Descript/Submagic Dec 2026 pricing/features | ideas only: explainable scoring, transcript editing, caption styles — all already local | free |

## C. Implementation (commits e4135fc, f03d647, 4664a1b, 65ea796 + this report)
1. **Explainable candidates** (`clipops_moments.py`): Arabic (Egyptian/MSA)
   keywords, ؟ questions, Arabic-Indic digits, sentence-boundary bonus/penalty,
   rank/title/reason(s)/excerpt/editable/status, `score_components`,
   `relative_score` (confidence explicitly `None` — no viral prediction),
   hard-reject near-empty windows with `rejected[]`, Arabic hook/title from
   source words (no invented English template), `rank_clips()` filter helper.
2. **Arabic captions** (`clipops_bilingual.py`): `wrap_caption/wrap_cues`
   (never break after binding words incl. عشان/بس/يعني/unaccented variants,
   never split mid-word), bidi-control stripping, combining-mark-aware
   visual length (vowelled MSA measured correctly), bilingual tool returns
   wrapped cues + RTL check.
3. **Caption export safety**: ASS override escaping + `WrapStyle: 2`,
   centisecond-correct ASS times, karaoke disabled for RTL (shaping preserved)
   with lead-in/gap `\k` and `word`/`text` schema support, `arabic_rtl`
   centred with Noto Sans Arabic; SRT blank-line injection closed, VTT payload
   escaped, shared `validate_cues()`, millisecond-correct SRT/VTT stamps.
4. **Clip-scoped sidecars rebased to 0** and clamped (`_cues`), words rebased
   with cues — SRT/VTT/ASS now align with exported clip files.
5. **NL instruction planner** (`clipops_instruction.py`, new Tools-tab tool
   `instruction-plan` + EN/AR input): "strongest 10 moments, 30-60s vertical,
   Arabic captions, speaker centered, export approved" → structured editable
   operations; plan-only, `executes: False`, approval gates preserved.
6. **Security**: shared `clipops_media_guard.MEDIA_INPUT_OPTIONS` (protocol/
   format/stream/pixel/alloc limits) in audio-QC/proxy/reframe/thumbnail
   FFmpeg calls; tools endpoint concurrency cap (429); instruction option
   type/length validated; `.gitignore` covers Drive OAuth/config/log;
   user-input errors log one line (no traceback/transcript noise).
7. **UX fixes**: caption-undo + tool-result cleared on project switch;
   `encoder` in PUBLIC_FIELDS (no silent reset) + VideoToolbox UI option;
   progress ratio fixed (object progress no longer shows ~1%) and clamped;
   shortcuts don't fire behind modal dialogs or steal Space/digits from
   focused buttons; queue/cache tools honestly relabelled "(diagnostic)".
8. **Stdlib HTTP smoke** (`tools/smoke_studio_http.py`): boots real server,
   session/CSRF flow, instruction-plan, cross-site + unauthenticated rejection.

## D. Testing
- Baseline: 284 tests OK, 96.1s. Final: **300 tests OK, 91.7s** (+16 new in
  `test_master_upgrade_20261231.py`), `node --check studio/app.js` OK,
  smoke **7/7 PASS**.
- Arabic validation is synthetic-fixture only: Egyptian/MSA/mixed wrap,
  binding-word, vowelled-MSA visual length, RTL karaoke, ASS escaping —
  measured pass/fail above; **no transcription-accuracy claim** (no real
  footage/ASR run here).
- Real-browser Playwright tests exist (`tools/test_studio_browser.py` in CI;
  tools variant not in CI) but could not run on this VM (no Playwright/
  Chromium) — stdlib smoke covers HTTP/session/tool flow only, not rendering.
- Hardware: CPU only measured; NVENC/QSV/VideoToolbox unvalidated here;
  macOS/Apple Silicon still unvalidated until Moe runs `clipops_test_kit.py`.
- Heuristics unvalidated on real client footage.

## E. Remaining roadmap (deferred, with reasons)
1. Render cancel (Popen + flag + button) — larger change, needs care with
   bundle atomicity; interim timeouts exist.
2. Wire BatchQueue/RenderCache into real rendering (with audit robustness
   fixes) or remove — currently labelled diagnostic.
3. Encoder benchmark gate (only pick hardware if measurably faster) +
   fallback trace; QSV device-init plumbing.
4. `_tool` per-project lock for mutating tools; archive zip caps/streaming;
   duplicate-project symlink/disk guards; update-check fetch hardening.
5. Focus preservation across redraws, proper tab semantics, api() timeout,
   retry-failed UI, queue position.
6. Add tools browser test to CI; exercise all 29 tools.
7. Real-footage validation: Arabic ASR accuracy, candidate quality, Moe Mac
   kit, 15-20 GB ingest re-test on target hardware.
8. $49 pilot readiness: this upgrade hardens export/caption correctness the
   pilot depends on; pricing/outreach remain founder decisions.

## F. Repository status
- Branch `feature/clipops-master-upgrade-20261231`; commits: `e4135fc`,
  `f03d647`, `4664a1b`, `65ea796`, + report commit. Draft PR opened against
  `feature/clipops-enhancements-20261222` (see PR link in delivery message);
  nothing merged.
- Launch: `bash START_CLIPOPS.sh` (see `docs/TRY_CLIPOPS.md`); tests:
  `python3 -m unittest discover`, `node --check studio/app.js`,
  `python3 tools/smoke_studio_http.py`.
