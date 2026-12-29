# Palmier Pro research and ClipOps adoption plan

**Research checked:** 29 December 2026

**Reference product:** [Palmier Pro](https://www.palmier.io/) (the application previously referred to as “Palmyer”)

## Findings from Palmier's current documentation

Palmier Pro is a native macOS multi-track video editor with a local MCP server. Its agent and human editor share the same projects and editing tools. Palmier separates a project from its timelines: a project can contain multiple alternate cuts, media assets, and agent chats. Its MCP documentation exposes focused project, media, timeline, speech, review, template, generation, and export tool families.

Relevant documented patterns:

- **Shared editor/agent state:** the app and external agents use the same tools against the same project; project and timeline identifiers let one agent session address more than one edit.
- **Timeline inspection before editing:** `get_timeline` exposes tracks, clips, effects, keyframes and comments; `inspect_timeline` renders one or more frames so an agent can inspect the visible result rather than editing blind.
- **History:** `manage_snapshots` supports named timeline snapshots. Palmier's `undo` is action-ID based and refuses to revert an agent action once a newer edit has touched the same timeline.
- **Media perception:** `inspect_media` can inspect exact frames, zoom into a region, transcribe audio, and distinguish speech, music and silence. Separate search, scene and beat tools contribute evidence for edits.
- **Human review:** comment threads can carry a frame/range and a note back into the agent chat. Share and Review links let viewers comment on a timeline without directly changing the edit.
- **Reusable editing knowledge:** templates are saved edit recipes, and the agent can apply them to later projects.
- **Interchange:** Palmier documents export to Premiere Pro XML, FCPXML and other formats. Its changelog records work on preserving titles, speed curves, connected audio, keyframes, mixed frame rates, and nested sequences.

The official changelog shows why reliability matters as much as feature count: Palmier recorded fixes for external MCP reconnects, long-running chat stability, shared transcription, proxy playback, XML timing, and cross-track synchronization.

## What this means for ClipOps

ClipOps currently models **source-relative short-form candidates**, not a general multi-track NLE timeline. The existing model is deliberately oriented around import, transcript, candidate ranking, reviewed cuts, captions, render/QC, named approval, and export. It would be unsafe to pretend that Palmier's multi-track operations can be copied directly into this model.

The most compatible improvements are the workflow-level patterns: shared history, explicit proposal/review boundaries, inspectable evidence, revision-aware edits, and reliable export validation. A true multi-track editor, nested timelines, and advanced FCPXML fidelity require a separate architecture phase.

## Implemented in this branch

### 1. Durable shared undo/redo

- Added `.clipops-history/` per project, with a bounded JSON index and compressed, immutable snapshot files.
- Snapshots include the transcript rows as well as project state, so undo/redo still works after the prior immutable transcript file has been collected by normal housekeeping.
- History is local to the private project; source media and rendered video files are not copied into the journal.
- History is bounded to 50 entries per direction, 16 MiB compressed per snapshot, 64 MiB expanded per snapshot, and 256 MiB total referenced snapshots.
- Project revisions are checked under the project worker lock. An undo/redo request with a stale revision is rejected rather than overwriting a newer human or agent edit.
- A failed project-state save rolls the history index back. Snapshot cleanup is best-effort after a successful save, so a cleanup problem cannot make a committed edit appear to have failed.
- Restoring editorial state invalidates render bundles, technical QC, caption-review attestations, and approvals. The user must inspect and render again before approval or delivery.

### 2. Browser and MCP share the same history

- The browser timeline's undo/redo controls and keyboard shortcuts call the project journal; they are no longer limited to a browser-session-only timing stack.
- The MCP bridge exposes `get_edit_history` and `restore_edit_history`. Restore requires both `confirm: true` and the exact project revision read from the history endpoint.
- Tool definitions carry explicit input/output schemas and MCP read-only, destructive, idempotency, and open-world hints. These hints complement, but never replace, server-side validation.

### 3. Preview before applying an agent edit

- Added read-only MCP tool `preview_candidate_edit`.
- It parses only the bounded edit grammar already supported by ClipOps (source start/end, title, CTA, and reviewed source-time removals).
- Preview returns a proposal marked `applied: false`; it does not write the project or render media.
- Applying changes still requires `apply_candidate_edit`, explicit confirmation, current timing, and the engine's in-lock optimistic check.

### 4. Mobile timeline controls

- Fixed narrow-screen overflow in the top-bar helpers and monitor action row.
- Kept the browser test's overflow diagnostic so regressions identify the actual overflowing elements.

## Verification

The following focused checks were run on the Windows development checkout:

- History unit tests: transcript undo/redo, redo-branch reset, stale revision rejection, symlink rejection, failed-save rollback.
- MCP contract tests: read-only preview, explicit confirmation, revision checks, structured history schemas, private-data redaction.
- Studio HTTP tests: history GET, confirmed restore, and rejection while a project worker is active.
- Real-browser timeline smoke in Microsoft Edge: edit, undo/redo, invalid cut rejection, stale external edit detection, and 390 px mobile reload.
- Python compilation and `node --check studio/app.js`.

The complete repository-wide unittest discovery was attempted but did not finish cleanly on this machine. It reported unrelated failures in the existing caption-review HTTP fixture, the demo end-to-end test, and two rendering/caption tests, then stalled in a long media-QC test and was stopped. Those failures are not represented as passing.

## Deliberately not claimed or implemented

ClipOps does **not** yet have Palmier's multi-track/timeline-ID model, nested timelines, actor-aware per-action undo across arbitrary track operations, shareable review links, named reusable editing templates, or Premiere/FCPXML interchange. These should not be claimed until the underlying project representation and acceptance tests exist.

## Recommended next increments

1. Add named, user-created project checkpoints on top of the same journal, including labels and an explicit restore confirmation.
2. Add an activity feed with stable action IDs, actor/source labels (human, Studio, MCP client), and field-level summaries.
3. Add an accept/reject proposal queue so agent edits can be reviewed as a batch rather than applied directly. Keep the direct mode opt-in and explicit.
4. Add an interchange exporter appropriate to the current cut-list model first (for example, a validated OTIO/EDL representation). Add FCPXML/XMEML only when multi-track, caption, audio and frame-rate mapping are fully specified and verified in target NLEs.
5. Add comments attached to source-time ranges and candidates, with an explicit human handoff to the agent.

## Primary references

- [Palmier Pro: What's Palmier Pro](https://www.palmier.io/docs/what-is-palmier-pro)
- [Palmier Pro: Agent and MCP](https://www.palmier.io/docs/agent-and-mcp)
- [Palmier Pro: Timeline editing](https://www.palmier.io/docs/timeline-editing)
- [Palmier Pro: Changelog](https://www.palmier.io/changelog)
- [OpenTimelineIO: Timeline structure](https://opentimelineio.readthedocs.io/en/latest/tutorials/otio-timeline-structure.html)
- [MCP: Server tool specification](https://modelcontextprotocol.org/specification/2026-07-28/server/tools)
- [MCP: Tool schema reference](https://modelcontextprotocol.org/specification/2026-07-28/schema)

Open-source implementation comparisons were also reviewed: [Cutline](https://github.com/Aepzie/cutline), [Cocut](https://github.com/KAiLun-PAN/Cocut), [MakeMyClip Editor](https://github.com/makemyclip/editor), and [OpenChatCut](https://github.com/0xsline/openchatcut). The reusable design lessons were shared project state, strict edit operations, visible agent activity, proposal review, and structured exports—not wholesale adoption of another editor's code or UI.
