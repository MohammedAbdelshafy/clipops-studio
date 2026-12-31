# ClipOps source-anchored beat storyboard

The Studio **Tools → Build beat storyboard** action creates a local, review-only visual plan for the selected candidate.

## What it does

- Groups the selected transcript cues into editorial beats using sentence boundaries, pauses, and the candidate's reviewed removed intervals.
- Generates stable beat IDs from original source word/cue anchors. Shortened timeline offsets do not replace source identity.
- Maps each visible source interval into the shortened candidate timeline after reviewed cuts.
- Emits a machine-readable \`storyboard.json\` manifest and a self-contained local \`index.html\` review page.
- Extracts one representative source still per beat with local FFmpeg and caches stills by source content, beat ID, source timestamp and preview configuration.
- Records beat-level render fingerprints that include source media, source ranges, transcript text, render settings and transition dependencies. These fingerprints are groundwork for incremental motion rendering.
- Flags partial transcript/cut intersections and beats without verified word-level anchors for human review.

The output is written under the current project's \`.clipops-tools/storyboards/<plan-id>/\` directory. Still images live in the accompanying \`frames/\` folder. Re-running the action with unchanged source media and beat timing reuses the still-frame cache.

## What it does not do

This increment does **not** render independent beat MP4s, join a final video, generate B-roll, infer visual semantics, or animate a HyperFrames composition. A render fingerprint is not evidence that a beat render exists. The \`cached_render_available\` field remains false until a future segment-renderer stores an actual verified output.

The existing ClipOps export path remains authoritative:

1. Review and adjust the candidate/cuts in Studio.
2. Review the beat storyboard and provide any visual/motion direction.
3. Render through the existing FFmpeg pipeline.
4. Inspect technical QC and the encoded media.
5. Require the existing named human approval of the exact final output before delivery.

No source footage, transcript, storyboard, or preview is sent to a provider. The tool never edits the project, applies cuts, grants approval, or publishes content.

## Source and timeline coordinates

All transcript anchors and beat source ranges are expressed in the original source's seconds. \`visible_ranges\` contains source and shortened-timeline start/end pairs for each section that survives the reviewed cut list. This allows downstream renderers and storyboard refreshes to preserve beat identity while recalculating display positions.

If a removed interval intersects part of a transcript cue, the beat retains the original wording but is marked for listening review. The storyboard does not silently rewrite the transcript or claim that only part of a spoken phrase was removed.

## Cache model

- **Frame cache:** real extracted JPEG stills, keyed by the source file SHA-256 plus the beat ID, timestamp and extraction settings.
- **Beat render fingerprint:** deterministic SHA-256 from source file hash(es), beat ID, opening anchor, transcript, source ranges, render settings, and previous/next transition dependencies.
- **Dependency scope:** changing a beat's own input changes its fingerprint. A renderer can also invalidate the transition(s) that depend on adjacent beats. This implementation records dependencies but does not perform final beat renders.

## Limits

- Maximum 120 beats; default 80 for one storyboard.
- Maximum 150,000 transcript cues and 2,000 removed intervals.
- Default preferred beat duration 8 seconds; a single long transcript cue is flagged rather than split at invented word boundaries.
- Representative stills are source frames, not designed storyboard art.
- Word-level anchor IDs are used only where the input transcript contains valid timed word records; otherwise the cue gets a deterministic fallback anchor.
- The storyboard is advisory. An editor must check meaning, pacing, framing, visual rights and audio/caption synchronization. The default motion suggestion is a generic opening-phrase emphasis, not semantic understanding of the scene.

## Regression tests

Run:

\`\`\`bash
python -m unittest -v test_clipops_beats.py
node --check studio/app.js
\`\`\`

Then run the full repository release gate and the existing Playwright browser smoke tests before shipping.
