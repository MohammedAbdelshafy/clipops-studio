# ClipOps source-anchored beat storyboard

ClipOps exposes two separate actions for the selected candidate:

- **Tools → Build beat storyboard** creates a source-anchored visual plan and local still-frame previews.
- **Tools → Render beat previews** uses the existing ClipOps FFmpeg editor renderer to create an independent 720p MP4 preview (plus SRT/VTT sidecars) for each beat.

## What it does

- Groups selected transcript cues into editorial beats using sentence boundaries, pauses and reviewed removed intervals.
- Generates stable beat IDs from original source word/cue anchors. Shortened-timeline offsets do not replace source identity.
- Maps each visible source interval into the shortened candidate timeline after reviewed cuts.
- Emits a machine-readable \`storyboard.json\` manifest and local \`index.html\` review page.
- Extracts one representative source still per beat with local FFmpeg and caches stills by source content, beat ID, timestamp and preview configuration.
- Records beat-level render fingerprints including source hash, beat text/ranges, settings and previous/next transition dependencies.
- When requested, renders each beat independently using \`pilot_edit.render\`; each cached bundle contains \`clip.mp4\`, \`captions.srt\`, \`captions.vtt\` and a cache manifest.
- Reuses a beat preview when source, transcript/anchor, beat range, transition dependencies and render settings are unchanged. A settings or source change creates a new key; only affected beat previews need rerendering.
- Embeds available MP4 previews in the local storyboard HTML so a reviewer can play beats individually.
- Flags partial transcript/cut intersections and beats without verified word-level anchors for human review.

Output lives under the current project's \`.clipops-tools/storyboards/<plan-id>/\` directory. Stills live in \`frames/\`; video previews live in \`beat-previews/<beat-id>-<fingerprint>/\`. All source media and outputs remain local.

## What it does not do

Beat MP4s are **review previews**, not final deliverables. They do not automatically apply the storyboard's proposed motion recipe or generate HyperFrames compositions. They do not join themselves into a final output, add generated B-roll or infer visual semantics. The default motion suggestion remains a conservative text-based proposal, not scene understanding.

The established final export path remains authoritative:

1. Review and adjust the candidate/cuts in Studio.
2. Review the source-anchored storyboard and beat-level preview clips; provide any visual/motion direction.
3. Render the complete candidate through the normal FFmpeg project renderer.
4. Inspect technical QC and the exact encoded media.
5. Require the existing named human approval of the exact final output before delivery.

No source footage, transcript, storyboard or preview is sent to a provider. Neither storyboard action edits the project, applies cuts, grants approval or publishes content.

## Source and timeline coordinates

All transcript anchors and beat source ranges use original source seconds. \`visible_ranges\` contains source and shortened-timeline pairs for sections surviving the reviewed cut list. This lets preview rendering retain beat identity while recalculating positions after a cut revision.

If a removed interval intersects part of a transcript cue, the beat retains the original wording but is marked for listening review. The storyboard does not silently rewrite the transcript or claim that only part of a spoken phrase was removed.

## Cache model

- **Frame cache:** extracted JPEG stills, keyed by source SHA-256, beat ID, timestamp and extraction settings.
- **Beat MP4 cache:** independent directory per beat, keyed by source SHA-256, beat ID/anchor, transcript, retained source ranges, render settings and transition dependencies.
- **Cache hit requirements:** a matching manifest and all three non-empty, non-symlink MP4/SRT/VTT files must exist. Partial/corrupt cache bundles are discarded and rebuilt under a per-beat lock.
- **Invalidation:** source, transcript, selected range, neighboring dependency or renderer setting changes produce a different fingerprint. Unchanged beats remain cache hits.
- The MP4 preview uses the same local editor render implementation as ClipOps, but is **not** a full HyperFrames motion-graphics renderer or the final approval artifact.

## Limits

- Maximum 120 beats; default maximum 80 in one storyboard.
- Maximum 150,000 transcript cues and 12 reviewed removal intervals.
- Default preferred beat duration 8 seconds; a long single cue is flagged rather than split at invented word boundaries.
- Beat previews are 720p review outputs; the final candidate must still be rendered and QC-checked through the normal delivery path.
- Representative stills are source frames, not designed storyboard art.
- Word-level anchors are used only where the input transcript contains valid timed word records; otherwise the cue gets a deterministic fallback anchor.
- An editor must check meaning, pacing, framing, visual rights and audio/caption synchronization. No model is used to claim that a proposed visual treatment is semantically correct.

## Regression tests

Run:

\`\`\`bash
python -m unittest -v test_clipops_beats.py
node --check studio/app.js
\`\`\`

Then run the full repository release gate and existing Playwright browser smoke tests before shipping.
