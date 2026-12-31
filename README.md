# ClipOps Studio

For the optional Astra 6.3 source-grounded editorial review workflow, see
[ASTRA_6_3_INDEX.md](ASTRA_6_3_INDEX.md) and [the workflow details](docs/ASTRA_6_3_WORKFLOW.md).


**Current scope: supervised local video editing and clipping pilot.** The repository implements private MP4/MOV/MKV/WebM import, optional offline transcription or reviewed timed JSON, clip discovery, edits, FFmpeg rendering, captions, technical QC, and approval-gated MP4/SRT/VTT export. It also retains the independent image-batching lane. It does **not** provide production multi-user accounts, public video hosting, or verified hands-off social publishing.

**Android hybrid Studio:** [Private full desktop-on-phone guide](docs/HYBRID_ANDROID_STUDIO.md). The APK opens the same Studio UI in an Android WebView using an owner-verified Tailscale laptop backend or account-gated Cloud Shell; Python/FFmpeg processing remains on that backend. The native Pocket trim workflow remains available offline. Backend connection is explicit, and projects/media are not synchronized between laptop and cloud engines.

**Android without Tailscale:** [Microsoft Dev Tunnels private, account-gated laptop bridge](docs/ANDROID_WITHOUT_TAILSCALE.md). Adds one-time laptop-console pairing for short-video testing only (Microsoft's 5 GB/month limit); keeps the existing Studio engine and Android app, with no public or paid hosting activated.

**Android phone:** [Run in account-restricted Google Cloud Shell](docs/ANDROID_CLOUD_SHELL.md) using `bash START_CLIPOPS_CLOUD_SHELL.sh` after opening the repository in Cloud Shell. This is a session-based private preview, not persistent hosting.

**Desktop release and outstanding work:** [November 20 integration audit](docs/DESKTOP_RELEASE_AUDIT_2026-11-20.md). Desktop is the primary local-processing product.

**Current competitive audit:** [December 30 desktop capability review and roadmap](docs/DESKTOP_COMPETITIVE_AUDIT_2026-12-30.md) compares documented editor capabilities, marks implemented/partial/missing features, and defines measurable acceptance gates.

Run `./launch-studio` after installing the free local dependencies. [First test](docs/TRY_CLIPOPS.md) · [Pilot guide](PILOT.md) · [Offline-first fallbacks](docs/FREE_FALLBACKS.md) · [Evidence and limits](docs/RC_HARDENING_RESULTS.md).

**Manual multi-account publishing desk:** Prepare account-specific captions and official platform upload handoffs for clips that passed technical QC and editorial approval. Posting remains a human action; the desk stores no platform credentials and does not claim to verify a live post. [Workflow and compliance limits](docs/MULTI_ACCOUNT_PUBLISHING_HANDOFF.md).

**Distribution research:** [Abondy / creator-network evaluation](docs/ABONDY_DISTRIBUTION_PLAN.md) separates owned-account handoff from opt-in creator networks; read-only research first, no spend or orders by default.

**Release gates:** [15–20 GiB ingest and editorial acceptance](docs/RC_SYNC_20GB_SECURITY_AND_EDITORIAL_GATES.md) and the [current release hardening checklist](docs/RELEASE_HARDENING_CHECKLIST.md). A genuine large-file acceptance run is still required; sparse fixtures do not prove 20 GiB support.

**Android QA:** [Current device matrix](android/QA_DEVICE_MATRIX.md) records the WebView client, CI scope and physical-device tests still outstanding.

**Local MCP agent bridge (new, first implementation):** Connect Codex, Claude Code or another MCP client to the same private ClipOps project root over stdio. Agents can inspect timed transcripts/candidates, search speech, propose cuts, run editorial checks, and apply confirmed candidate/transcript edits with revision guards. It does not render, approve or publish. [Setup and safeguards](docs/MCP_AGENT_BRIDGE.md).

**Desktop creative-review improvements (merged and locally testable):** In **Creative review**, use **Find source moments** to search the existing timestamped transcript in English or Arabic and preview selected in/out points. Use **Analyze visual scene changes** to inspect real frame transitions of that candidate using local FFmpeg. Nothing cuts or changes approvals until you apply and rerender the reviewed edit. [Implementation and constraints](docs/COMPETITIVE_UPGRADE_2026-11-20.md).

**Source-anchored beat storyboard and cached beat previews:** In **Tools → Build beat storyboard**, turn a selected candidate's transcript into stable source-anchored beats, map them onto the shortened timeline, and cache source-frame previews. **Tools → Render beat previews** then uses the existing FFmpeg editor renderer to create independent 720p MP4/SRT/VTT preview bundles with per-beat cache fingerprints; unchanged beats are reused. These are review previews, not final approved exports or HyperFrames motion compositions. The normal full-candidate FFmpeg/QC/approval path remains authoritative. [Design, cache boundaries and regression tests](docs/BEAT_STORYBOARD.md).

**Local AI editorial assistant:** The desktop Tools panel includes **Local AI status** and **AI creative assistant**. The default local provider is Ollama with Qwen3.5-4B; the assistant produces transcript-grounded hook/title/visual-beat proposals and does not modify projects or publish. [Model selection, setup and privacy boundaries](docs/LOCAL_AI.md).

**Daily social intelligence:** Import official platform or Metricool CSV/JSON exports, optionally watch public YouTube channel RSS, and generate private JSON/Markdown/HTML reports with per-platform baselines and measured snapshot changes. Windows Task Scheduler and macOS LaunchAgent installers are included. No auto-publishing or private-platform scraping. [Import format, scheduling and limits](docs/SOCIAL_INTELLIGENCE.md).

**Astra 6.3 desktop review:** Use **Tools → Astra 6.3 review** on a project with an immutable timed transcript. Studio produces a deterministic evidence report in the project's private `.clipops-tools/astra-reports/` artifact folder; it does not modify project state or the timeline, call a hosted model, render, approve or publish. The command-line report workflow remains available. [Astra 6.3 workflow and evidence rules](docs/ASTRA_6_3_WORKFLOW.md).

**Cross-platform handoff:** Moe can clone the shared branch on macOS, install local dependencies and the same model independently, and fast-forward the code without sharing source footage or local project roots. [Windows/macOS setup and safe update workflow](docs/SHARING_WITH_MOE.md).

**Free-first provider strategy:** documents the current Zapier, Cloudflare, OpenRouter, Hugging Face, NVIDIA, Metricool and ClippingAlpha fit and usage boundaries. Local editing never depends on a cloud account. [Provider matrix and no-cost architecture](docs/PROVIDER_STRATEGY.md).

> **Historical roadmap:** The Remotion generator documented below was scoped in October 2026 but is **not** in this repository. It is separate from the implemented FFmpeg pilot. Historical test claims refer to their recorded environments, not the current browser test.

## Planned pipeline: layout (not in this repo yet)

> The tree below is the planned Remotion video pipeline — none of these
> paths exist in this checkout. Kept for reference until the pipeline is
> committed or this section is trimmed.

```
clipops-studio/
  template/               Remotion project (the renderer)
    src/Promo.tsx         Scene-schema + 5 animated scene kinds
    src/Root.tsx          Composition (dynamic duration via calculateMetadata)
    src/index.ts          registerRoot
    remotion.config.ts    Browser executable (CLIPOPS_BROWSER override)
    props.json            The per-video prompt file (written by generator)
    package.json          Pins: remotion@4.0.520, zod@4.4.3 (do not downgrade zod —
                          4.0.520 hard-requires zod 4.x)
    tsconfig.json
  generate-video.mjs      Brief JSON → props.json → remotion render → out/<slug>/<slug>.mp4
  workflow/
    WORKFLOW.md           How to run the 7-stage chain (subagents or solo)
    stages/               7 ready-to-use subagent prompts:
      analysis.md → brand.md → script.md → motion.md →
      build.md → choreography.md → review.md
  out/<slug>/             Per-video artifacts:
    brief.json, analysis.md … review.md, <slug>.mp4
```

## Quick start

> The Remotion block below is planned (see note at top). The batch lane
> block after it is what ships in this repo.

```bash
cd ~/workspace/clipops-studio/template && bun install   # once
cd ~/workspace/clipops-studio
node generate-video.mjs brief.json
```

`brief.json` example:

```json
{
  "product": "P4 Lead Cleaner",
  "tagline": "Dead lists in; Verified leads out; 48 hours",
  "price": "$499",
  "priceNote": "First 1,000 rows free",
  "cta": "Reply CLEAN for your free sample",
  "brandColor": "#7c3aed"
}
```

No `scenes` given → the generator auto-builds: title → bullets → price → cta.
Pass explicit `scenes[]` for full control (kinds: `title|bullets|price|logo|cta`,
each `{kind, lines[1-5], durationInFrames[15-300]}`).

## Full pipeline (planned — not in this repo yet)

Follow `workflow/WORKFLOW.md`: run the 7 stage prompts as sequential subagents
into `out/<slug>/`. Only a Stage-7 **APPROVE** goes to render.

## Render host requirement (planned pipeline)

Frame capture needs a real, working Chrome/Chromium. Set:

```bash
export CLIPOPS_BROWSER=/path/to/working/chrome
```

Known-bad: this VM's `/opt/meta-chromium/chrome` (Chromium 152) cannot load
any page in this environment (verified: `data:`, `file://`, `http://127.0.0.1`
all produce no output), so `remotion render` fails at frame capture with
`net::ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS`. **Bundling reaches 100%**
— the failure is the browser environment, not the project. Render on any host
with working Chrome (Playwright's bundled Chromium, chrome-for-testing, or
plain Google Chrome). Expected render for a 3–7s 720p promo: <60s end-to-end.

## What was verified on 2026-10-04 (spike environment — not this repo)

- `bun install`: 242 packages, clean.
- `node generate-video.mjs` with a P4 brief: `props.json` written and valid,
  `remotion render` **bundling reached 100%**.
- mp4 frame capture: blocked by the browser environment (above). Not claimed.
- Plan correction: the spike plan assumed `bunx` on PATH — it is not in this
  environment. `generate-video.mjs` now shells out to the template's own
  `node_modules/.bin/remotion` binary (deterministic, no PATH dependency).
- All 7 stage prompts reviewed as complete, self-contained subagent
  instructions with inputs, outputs, and acceptance criteria.

## Possible service offer (not currently deliverable from this repo)

- Up to **10 short-form promo videos** (720p, 3–7s each) via the 7-stage pipeline.
- You review the stage artifacts (script, brand, motion) **before** render —
  2 revision rounds included.
- Delivered: mp4 files + the Remotion project + all 7 stage docs per video,
  so you own the pipeline, not just the output.
- Turnaround: 48 hours per batch of 5.
- What it is not: no live-action filming, no licensed music/stock, no
  platform upload management. Renders happen on a working host (ours).

## Design decisions (planned pipeline)

- **Video as data, not timeline.** `props.json` is the video. Swap values, get
  a different video, never touch code.
- **Template frozen by default.** Only Stage 5 may edit template code, only
  for flagged gaps, only additive. The five scene kinds cover promos; new
  kinds are a scoped change, not a rewrite.
- **Artifacts are the product.** The 7 markdown files are what make this
  sellable: the client sees and overrules decisions before render, and the
  pipeline is auditable.
- **Not ported** (per plan): no desktop app, no editor UI, no preview server.
  Headless generation + mp4 is the product.

## Overnight image batch lane (Gemini Batch API)

`batch_images.py` — stdlib-only client that submits image-generation jobs to
the Gemini **Batch** API at 50% pricing and collects per-key results. Built
for overnight FanForge/ClipOps asset runs (product shots, ad creatives,
thumbnails) while the video pipeline handles motion.

- **Model:** `gemini-3-pro-image`. **Pricing (Batch, verified 2026-10-05):**
  $0.067 per 1K/2K image, $1.00/1M text input, $6.00/1M thinking+text output
  → **$0.0732 per 2K image** at default token assumptions. (4K Batch pricing
  is unverified — `estimate_cost` refuses it rather than inventing a number.)
- **Limits:** 24h turnaround target · job **expires at 48h** with no results ·
  results kept 6 weeks.
- **Auth:** the stored `custom.gemini` connector (live since 2026-10-05 —
  verified end-to-end against the real API) with `GEMINI_API_KEY` /
  `GOOGLE_API_KEY` env as fallback. With neither, the client runs in
  **dry-run mode**: it builds the exact JSONL payload and the cost estimate
  with zero network I/O. Keys are never printed or logged.
- **Transport:** batch endpoints verified against the official Batch API guide
  (ai.google.dev/api/batch-mode, 2026-10-05): `POST
  /v1beta/models/{model}:batchGenerateContent` → poll `GET
  /v1beta/batches/{id}` → download the output JSONL → parse per key. The
  Files API upload/download adapter is marked `NEEDS_LIVE_VERIFICATION` —
  run one live dry-run before first paid use.

```bash
cd ~/workspace/clipops-studio
python3 batch_images.py --prompt "product photo of a red sneaker" \
  --prompt "hero banner, neon gym" --name "fanforge-overnight"
# dry-run without a key: prints the JSONL path + cost plan, touches nothing
GEMINI_API_KEY=... python3 batch_images.py --file prompts.txt --name "run-1"
python3 -m unittest test_batch_images -v   # 34 hermetic tests
```

Lifecycle API: `GeminiBatchClient().run_overnight(prompts, name)` →
`create_batch` → `wait` (raises `BatchExpired`/`BatchFailed`) →
`download_results` → `{key: {ok, response|error}}`. Corrupt output lines are
recorded under `_failed_lines`, never fatal.
