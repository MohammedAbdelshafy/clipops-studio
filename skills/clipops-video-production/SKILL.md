---
name: clipops-video-production
description: Run ClipOps' supervised local video-production workflow from authorized source footage through transcript review, cut planning, source-anchored storyboard, FFmpeg rendering, QC and exact-output human approval.
---

# ClipOps video production

Use this skill when a user asks to produce, clip, edit, caption, storyboard, or prepare authorized footage for short-form or landscape delivery.

## Operating contract

- Treat the active local ClipOps project as the source of truth. Read `AGENTS.md`, `CONTEXT.md`, `PILOT.md` and the relevant runbook before making changes.
- Preserve original media and transcripts. Work in the private project directory.
- Keep source timestamps distinct from shortened edited-timeline positions.
- Use the existing pilot, Studio, transcript-review, caption-review, FFmpeg, QC, history and approval modules. Do not create a parallel editing application.
- All suggestions are proposals until the editor applies them. All delivery requires the existing named reviewer approval of the exact final bytes and rights confirmation.
- Keep media local. Do not silently upload footage, call paid providers, publish, or send customer material to an external service.
- Do not claim HyperFrames/Remotion motion-graphics composition, semantic visual search, or automatic active-speaker tracking is implemented. ClipOps does render independent 720p beat preview MP4s through its existing FFmpeg editor renderer; these are not final deliverables or HyperFrames animations. The complete approved final renderer remains the normal ClipOps FFmpeg path.

## Inputs

Collect or inspect:
- Authorized source video and audio.
- Optional reviewed transcript JSON or an explicitly configured offline ASR model.
- Target platform and aspect ratio.
- Style/preset, audience, desired clip duration and output resolution.
- Optional local reference footage and rights-cleared B-roll.
- Named reviewer and rights confirmation before delivery.

If an essential parameter is absent, use the current project/platform defaults and make the assumption visible. Do not block the workflow on optional B-roll.

## Workflow

### 1. Preflight and safe ingest

1. Check the source with the existing FFprobe/pilot validation path.
2. Confirm media type, duration, dimensions, audio stream and available disk.
3. Work from a source reference where supported; do not rewrite or normalize the original.
4. Keep project data under the private local root. Respect existing locks, resumable upload state and source-change checks.
5. Use optional proxy generation for review only. Final rendering must use the original source.

### 2. Transcription and rough-cut review

1. Use an imported, human-reviewed timed transcript or the configured offline ASR path.
2. Preserve source-relative cue and word timings. Do not invent word timings or rewrite uncertain speech.
3. Run source-grounded candidate ranking and review the actual opening, claim, qualification and payoff.
4. Generate pause/filler/false-start cut proposals only where supported by transcript or measured audio evidence.
5. Listen to every proposed boundary. Preserve deliberate pauses, complete thoughts and the preferred final complete take.
6. Apply only editor-confirmed cuts through the existing project edit API. Use revision guards and keep undo/history available.
7. Review captions individually, including Arabic/Egyptian Arabic, English, Franco/code-switching, RTL order, speaker labels and crosstalk.

### 3. Source-anchored beat storyboard

1. Open Studio **Tools → Build beat storyboard** for the selected candidate.
2. Review `storyboard.json` and the local `index.html` artifact.
3. Check every beat's stable ID, opening word/cue anchor, source interval, shortened timeline interval, local source-frame preview and motion suggestion.
4. Inspect warnings for partially removed transcript cues, missing word-level anchors, missing frames and long single-cue beats.
5. Use **Tools → Render beat previews** to create independent 720p MP4/SRT/VTT previews for each beat. The action reuses the existing `pilot_edit.render` implementation and stores one fingerprinted bundle per beat.
6. Review each beat preview in the storyboard page. A cache hit is valid only when its manifest and MP4/SRT/VTT sidecars are present and non-empty. Source, settings or transition-dependency changes invalidate affected beat bundles.
7. Treat the opening-phrase reveal as a conservative draft motion recipe, not scene understanding. Add B-roll only when the asset is local, rights-cleared and editor-approved.
8. When cuts change, regenerate the storyboard and beat previews. Confirm source anchors remain stable and edited timeline positions update.
9. Beat MP4s remain review previews, not approved final output. They do not contain generated HyperFrames motion graphics or replace the complete candidate render, QC and exact-output approval path.

### 4. Astra 6.3 evidence review

1. Use **Tools → Astra 6.3 review** when the project contains an immutable timed transcript.
2. Review candidate evidence coverage, verbatim excerpts, structural warnings and the required human-review checklist.
3. Treat heuristic candidates and evidence-coverage percentages as review prioritization only; they are not a virality prediction or editorial approval.
4. The Astra report is saved under the project's private `.clipops-tools/astra-reports/` artifact folder and does not alter project state or timeline. It is not a media QC pass, rights clearance or publish permission.

### 5. Render, inspect and revise

1. Render through the existing ClipOps `pilot_edit.render` / project render path and approved project settings.
2. Keep the platform preset, frame geometry, captions, speaker colors, crop/framing, audio cleanup and approved brand settings explicit.
3. Use the existing FFmpeg/FFprobe checks and QC reports. Validate full decode, duration, dimensions, A/V synchronization, loudness/true peak, black/freeze intervals, caption timing/layout and source bounds.
4. Inspect the encoded media visually and by listening at normal speed. Automated checks do not establish story completeness, meaning, visual quality, consent or rights.
5. On revision, change the source project through existing edit APIs, rerender and repeat QC. Never reuse stale approvals after any content-affecting change.

### 6. Exact-output approval and delivery

1. Confirm every required caption cue received its individual review.
2. Present the exact rendered output for a named reviewer.
3. Confirm rights for the exact source, music, logos and B-roll used.
4. Require the existing named approval for exact rendered bytes before export.
5. Export the approved MP4 with editable SRT/VTT and existing approved delivery metadata.
6. Never treat a local approval pack, tool run, upload handoff or platform draft as proof of publication.

### 6. Reuse and template management

1. Reuse the existing local brand/template store for approved fonts, colors, caption style and project preset.
2. Save a new template only after an editor explicitly accepts the style.
3. Keep each video's footage, transcript, storyboard, edit notes, QC and approvals separate.
4. Do not place customer footage, transcripts, API credentials or project paths in Git or the reusable skill.
5. After completing a project, record measured timings and observed issues without turning unverified view/virality guesses into performance claims.

### 7. Local AI assistance and daily platform intelligence

1. Check **Tools → Local AI status** before invoking model-backed suggestions. The default local model is Ollama Qwen3.5-4B. If the service/model is absent, continue the deterministic offline workflow; never block editing on optional AI.
2. Use **Tools → AI creative assistant** only after the transcript and selected candidate are reviewed. It receives a bounded clip transcript, returns alternative hooks/titles and source-anchored visual ideas, and must not be treated as a transcript correction, cut decision, factual verifier or approval.
3. Reject any generated visual idea whose opening phrase cannot be found in the transcript. Check every hook, title, claim, language choice, pronunciation-sensitive wording, and visual instruction manually.
4. For first-party performance review, use **Tools → Daily social intelligence**. Import authorized CSV/JSON exports from the private social-intelligence inbox. Compare posts only within the same platform/account. Preserve unavailable metrics as unknown and do not turn them into zero.
5. Public YouTube RSS can identify new uploads from an explicitly configured watchlist; it does not provide performance analytics. Do not infer views, retention or reach from RSS.
6. Keep the daily report read-only. Do not scrape gated/private endpoints, collect viewer personal data, schedule or publish posts, join campaigns, or send outreach.
7. Local transcript inference remains on the loopback Ollama API. Do not upload footage, audio, faces, customer transcripts or credentials to a hosted/free model without a separate data-flow and consent review.

## Deliverables

For the reviewed project, aim to provide:
- Approved MP4.
- SRT and VTT sidecars.
- Editable transcript/source timing.
- Cut/edit history.
- Beat storyboard HTML and JSON manifest.
- QC report and any warnings.
- Exact-output approval record and rights confirmation.

## Stop conditions

Stop before final export when the transcript is materially uncertain, cut boundaries change meaning, source media changes unexpectedly, QC fails, caption review is incomplete, asset rights are unclear, or named exact-output approval is absent. Explain the blocker and preserve the project for review.

## Acceptance checks

Run focused tests for any changed module, then follow `AGENTS.md`:
\`\`\`bash
python -m unittest discover -v
node --check studio/app.js
\`\`\`

For Studio UI changes, also run the repository Playwright browser smoke workflow. Test on the supported workstation/OS and representative authorized media before claiming production readiness.
