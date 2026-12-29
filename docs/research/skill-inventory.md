# ClipOps skill inventory

Snapshot: 2026-11-29. The repository already contained `clipping`, `transcription-captions`, `video-generation`, `scheduling-publishing`, `clipops-editorial-intelligence`, `clipops-large-media-safety` and `clipops-agentops-release`. The available Codex cloud catalog and the local `/home/agent/.codex/skills` inventory were searched; no Antigravity inventory was present at the usual `/home/agent/.gemini` or `/home/agent/.config/Antigravity` paths. That does not prove it is absent on another machine.

Four project-authored playbooks cover editorial direction and retention, multicamera/reference/visual work, Arabic and audio review, and hardware/export/rights review. They are agent instructions, not background agents or implemented editing features. Existing playbooks remain in place.

| Candidate | Evidence reviewed | Decision |
|---|---|---|
| [Official HyperFrames](https://github.com/heygen-com/hyperframes/tree/81959201f0acb2e265e4d8c30daa89ffc1c9607d/skills/hyperframes) | Pinned `SKILL.md` and limited file listing; Apache-2.0 repository. CLI instructions include `npx` and optional hosted workflows. | Reference only; the full skill tree, CLI and their network behavior have not been audited. |
| [Remotion agent plugin](https://github.com/remotion-dev/agent-plugin/tree/2df5a410f024129d5a6708460db860ff5e1ad6d2) | MIT repository metadata and tree; license skill read. Remotion runtime has separate commercial terms. | Reference only; no runtime installation. |
| Auto-Editor skills | Searched the available catalog for `auto-editor`; no clearly official skill was identified in the first results. | Existing FFmpeg workflow retained; no installation. |
| [yerinsabraham/video-edit-skill](https://github.com/yerinsabraham/video-edit-skill/tree/fe3b1981a99dac66b71f40823c5f3e8b856cbdcd) | Apache-2.0 metadata and tree; 42 script-like files. | Not installed; scripts have not been audited. |
| [kajisho5/video-editing-skill](https://github.com/kajisho5/video-editing-skill/tree/aa3cc6fcc7fdebdf0c7b6aa2334904c751f05d44) | MIT metadata and tree; 42 script-like files. | Not installed; scripts have not been audited. |
| [kajisho5/ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill/tree/9a13176071518e1343dea6b37a88d18579ac2383) | MIT metadata and tree; catalog entry was discovery-only, with no verified install pin. | Not installed; larger script tree and installation remain unaudited. |
| [zaddy99999/video-editing-skills](https://github.com/zaddy99999/video-editing-skills/tree/e2b8e1c3d1685de0a4f3d00efbf758988244c492) | MIT metadata and tree; 30 script-like files. | Not installed; scripts have not been audited. |
| [iamaanahmad/agents-video-editing-skills](https://github.com/iamaanahmad/agents-video-editing-skills/tree/981466bde5d5044d08cb5af391770bfd16f9c4e4) | MIT license, the `video-qa` instructions and its only bundled script inspected at the pinned commit. The script uses the standard library and invokes ffprobe without a shell. | Selected only `video-qa` under `skills/vendor-video-qa`, with its license, corrected invocation and local-only protocol restriction. The installer and other skills were not executed or audited. |
| [Taste Skill](https://github.com/Leonxlnx/taste-skill/tree/952435f63acece7d2fcb4b4d3c1786c1c43603e0) | MIT metadata and tree; numerous scripts and assets. | Reference only; no installer or assets executed. |
| [Impeccable](https://github.com/pbakaus/impeccable/tree/9d715cc4f5564a990ca8345abfdd5df6dc9b41c8) | Apache-2.0 and pinned main instructions inspected; setup describes a binary that may download on first run. | Reference only; no binary or hooks installed. |
| Figma MCP | Figma tools are exposed in this session; no project design file was supplied. | Available as a potential integration, not exercised or claimed integrated. |
| Playwright CLI | Local CLI reports 1.62.0; the repository's browser smoke ran with Chromium on the reconstructed baseline. | Reuse existing local browser test; no duplicate install. |

For the selected `video-qa` skill, the upstream files were fetched by full commit and their Git blob hashes checked before use. The local probe was run against a synthetic render and rejected an HLS playlist referencing HTTP with `Protocol 'http' not on whitelist`. This does not constitute an audit of other upstream files or a promise about other FFmpeg builds.
