# ClipOps — Social + Meta Intelligence + Looping (2026-12-31)

Branch `feature/clipops-master-upgrade-20261231`, draft PR #41 (base
`feature/clipops-enhancements-20261222`). Nothing merged, deployed, or
published. Free-only, local-first: no platform API calls, no scraping, no
credentials, no media/transcript leaves the machine. All scores are
heuristics for editorial review — no reach/viral/algorithm claims.

## What was built (`clipops_social.py`, 3 new Tools-tab tools: 29 → 32)

### Social intelligence (`social-pack`)
- Platform profiles as data for Instagram Reels, Facebook Reels, TikTok,
  YouTube Shorts: aspect/resolution, duration guidance, safe-zone
  fractions (top/bottom/sides/right rail), caption placement, cover
  guidance, hashtag cap — each with a named source + check date.
- `validate_clip_plan()` warnings (aspect, duration limit, caption in UI
  zone, safe-zone margins, late hook, no captions).
- Posting pack v2 per platform: hook line + variants, EN caption, Arabic
  caption (from Arabic source words when present; otherwise a generic
  Arabic CTA template explicitly flagged needs-translation/review — no
  fake translation, no invented claims), CTA variants EN/AR, hashtag sets
  (niche/local/broad, capped), first comments EN/AR, cover text from
  source words.
- Performance feedback loop: manual metrics CSV import
  (`platform,clip,views,likes,comments,shares,saves,watch_through,
  hook_type,duration_s`) → aggregates by platform/hook type/duration
  bucket, ranked insights, and opt-in ranking weights clamped 0.8–1.2.
  Groups with n<10 are reported insufficient and get neutral weight 1.0;
  associations only, no causal claims. UI: paste CSV in Tools tab.

### Meta intelligence (`meta-pack`)
- IG vs FB differences (safe zone, captions, caption copy/link behaviour
  guidance, cover, duration), cross-post checklist.
- Dry-run publish manifest (JSON): `dry_run: true`, `publish: false`,
  `api_calls: 0`, approval gate fields (`required: true, approved: false,
  rights_confirmed: false`). Manifest only — ClipOps does not publish.
- Ad-creative readiness checklist (hook timing, burned captions,
  safe-zone incl. 40% bottom with disclaimer, CTA, 9:16, primary-text
  guidance, aspect variants 9:16/4:5/1:1). Labelled heuristic, not Meta
  policy or approval prediction.

### Looping (`loop-plan`)
- Loop score with components: opening/closing lexical similarity,
  callback/question ending, sentence completeness, optional audio-energy
  similarity; edit suggestions (callback line, trim to sentence end).
- Loop-point finder over cue boundaries within duration guardrails.
- Seamless loop render: FFmpeg `xfade` + `acrossfade` tail→head
  crossfade (output = duration − crossfade), guardrails (clip ≥3s,
  crossfade 0.2s–min(2s, duration/4)), shared media-input hardening,
  plan-only by default; rendering is opt-in and local. Verified with a
  real synthetic ffmpeg render in tests.

## PR #41 audit fixes (same round)
Audit verdict was merge-after-fixes, 3× P1, no P0
(`clipops-pr41-audit-2026-12-31.md` in goal files).
- P1-1 SRT/VTT: overlapping/unsorted cues now sorted + clamped instead of
  hard-failing export; hard-fail kept for non-finite/negative/end≤start/
  empty. Inputs not mutated.
- P1-2 ASS: newlines stripped in escaping (fake `Dialogue:` injection via
  karaoke words closed; intentional cue line breaks preserved as `\N`);
  `build_ass` validates finite `0 <= start < end`.
- P1-3 Fragile update-checker test no longer depends on checkout tracking
  state; release-gate workflow now triggers on PRs to the stacked bases
  (`feature/clipops-enhancements-20261222`,
  `review/clipops-consolidated-upgrade-20261129`) so PR #41 gets checks.
- P2 fixed: NL planner negation ("do not export, no captions, not
  vertical" no longer plans those ops; negated captions explicit),
  unparsed clauses reported, empty instruction asks instead of silently
  substituting a default plan, Ctrl+Z no longer fires behind a modal,
  tool-result race on mid-run project switch dropped, karaoke word end
  clamped to clip end, wrap-caption docstring corrected, moments
  `rejected[]` deduplicated.
- P2 noted, not changed: global tool concurrency cap blocks health during
  long tools (acceptable single-user loopback); media-guard format
  whitelist means audio-QC on bare .mp3/.wav fails (intended video
  intake; revisit if audio-only QC is wanted); wrap overflow line can
  exceed max_line by design (flagged by RTL check, nothing dropped).

## Sources (checked 2026-12-31, secondary summaries of platform guides)
- Meta Reels safe zone 14%/35%/6%, disclaimer 40% bottom, 1440×2560 ads
  resolution, FB Reels ads no auto-caption: Meta Ads Guide via
  https://www.hypesonic.com/ad-specs/meta-reels-safe-zone (updated
  2026-12-02) and https://primores.org/blog/meta-ads-safe-zones/
- TikTok safe zone top 240 / bottom 660 / sides 120 / right rail 300 at
  1080×1920, account-dependent duration: TikTok In-Feed template via
  https://gmb-club.com/en/blog/tiktok-video-size (updated 2026-12-23).
  Caption limit reports conflict (2200 vs 4000); 2200 used, unverified.
- YouTube Shorts ≤180s square/vertical: YouTube Help via
  https://hookvox.com/en/guides/youtube-shorts-size-and-length.
  YouTube publishes no safe-zone numbers — Shorts margins are heuristic
  and labelled as such in the profile data.

## Tests
- Before: 300 claimed; audit rerun 299/300 (fragile update-checker test).
- After: 318 tests (18 new in `test_clipops_social.py`, incl. real
  synthetic loop render + audit regressions), full suite green,
  `node --check studio/app.js` OK, HTTP smoke 7/7. Exact final rerun
  counts are in the delivery report for this round.

## Honest limits
- No live trend/algorithm data; hashtag/hook/duration guidance is
  heuristic and unvalidated on real accounts or real footage.
- No publishing integration; manifest is a planning artifact only.
- Platform specs change; profiles carry source + check date and should
  be re-verified before client delivery. TikTok caption limit and
  Shorts safe zone are explicitly unverified/heuristic.
- macOS/VideoToolbox and real-footage validation still pending (Moe kit).

## Launch / verify
- `bash START_CLIPOPS.sh` → Tools tab: Social pack / Meta pack / Loop plan
- `python3 -m unittest discover` · `python3 tools/smoke_studio_http.py`
- `python3 -m unittest test_clipops_social -v`
