# ClipOps Studio — local MCP agent bridge

Status: first independent MCP integration, built on the 2026-12-22 enhancement branch.

## Why this exists

Palmier Pro demonstrates a useful editing pattern: the agent can inspect a real project, search speech, reason about footage and cuts, make normal edits, and leave the human in the same review workflow. ClipOps already has transcript search, source-relative candidate cuts, transcript editing, scene review, editorial checks, project duplication, autosave and an approval-gated renderer. This bridge makes those existing operations available to MCP-compatible agents.

The bridge is an independent implementation built against ClipOps' own project model and APIs. It does not copy Palmier source code. Palmier's historical source releases through v0.7.6 are GPLv3; later binary releases are proprietary. The current ClipOps build remains separate.

## Transport and privacy

- Transport is MCP over **stdio**. The process does not open a TCP port or expose an HTTP endpoint.
- The user selects one private local project root using --root or CLIPOPS_ROOT.
- Agent-visible project summaries omit source filesystem paths, model paths, render paths, and file hashes.
- All timestamps are source-relative seconds.
- The bridge uses the existing ClipOps project engine and its project lock for edits.
- JSON-RPC output is written only to stdout. Diagnostics go to stderr.

Do not point the bridge at a shared or public folder. Use the same private project root configured in the ClipOps Studio launcher.

## Tools exposed

| Tool | Behavior |
|---|---|
| list_projects | Lists local projects with source-path and hash redaction. |
| get_timeline | Returns the current source-relative transcript, real word timings when available, candidate ranges, edit history and a transcript SHA-256. |
| search_transcript | Finds a phrase in the local timed transcript and returns source timestamps. |
| propose_cuts | Ranks possible cut windows from the saved transcript using existing offline heuristics. It does not create candidates. |
| inspect_candidate | Runs the existing source-grounded editorial review and skill checks. Optional scene detection uses local FFmpeg and is read-only. |
| apply_candidate_edit | Edits one candidate's title/copy or source-time range after explicit confirmation and a timing conflict check. |
| apply_transcript_revision | Replaces the timed transcript after explicit confirmation and a matching revision digest. |
| create_project_version | Duplicates a project for a separate platform/editorial version; the original is unchanged and copied approvals return to pending. |

## Mutating-tool safeguards

The bridge never renders, approves, exports, uploads, schedules or publishes. Those operations remain in the normal ClipOps Studio workflow with its existing human approval and rights gates.

Both mutation tools require confirm=true. Candidate edits also require the expected start and end returned by get_timeline. The bridge re-reads the candidate and passes the current source timing, remove ranges and punch-ins to pilot.edit_project, which checks them under the project's existing lock. A stale request fails instead of overwriting a newer edit.

Transcript edits require the SHA-256 token returned by get_timeline. If a person or another process changes the transcript first, the agent must fetch the timeline again and reconcile its edit. Successful changes schedule the existing debounced local recovery snapshot. ClipOps resets affected approval/render state as required.

Project-version creation duplicates the project folder and resets approval state to pending. It is a safe separate-project workflow, not shared multi-track timeline editing.

## Install / connect

Install ClipOps' existing Python dependencies as described in PILOT.md. The bridge uses Python standard-library JSON-RPC plus the existing project modules; there is no additional runtime dependency.

Linux/macOS example:

~~~json
{
  "mcpServers": {
    "clipops": {
      "command": "/absolute/path/to/clipops-studio/.venv/bin/python",
      "args": [
        "/absolute/path/to/clipops-studio/clipops_mcp_server.py",
        "--root",
        "/absolute/private/path/to/out/pilot"
      ]
    }
  }
}
~~~

Windows example:

~~~json
{
  "mcpServers": {
    "clipops": {
      "command": "C:\\Python312\\python.exe",
      "args": [
        "C:\\path\\to\\clipops-studio\\clipops_mcp_server.py",
        "--root",
        "C:\\private\\clipops\\out\\pilot"
      ]
    }
  }
}
~~~

The JSON snippet belongs in the MCP server configuration file for the agent client. Use the exact Python executable, repository path and private project root on the workstation. Do not put API keys or credentials in this configuration.

Standalone smoke check:

~~~bash
python clipops_mcp_server.py --root /absolute/private/path/to/out/pilot
~~~

The process waits for MCP JSON-RPC messages on stdin. It is not an interactive CLI; launch it through an MCP client.

## Example agent tasks

- "List my ClipOps projects, then inspect the transcript and candidates in project PROJECT_ID."
- "Find where the speaker mentions customer retention and give me the source timestamps."
- "Propose eight 20–45 second clips for an educational audience, but do not add them to the project."
- "Inspect candidate c03 and report story, transcript and visual-scene risks."
- "Create a separate Shorts version of this project. Keep the original unchanged."
- "Apply this exact candidate timing/title change after I confirm it; do not render or approve it."

## Current limitations / next stages

This first bridge exposes ClipOps' present cut-list model, not Palmier's full non-linear editor. It does not yet expose nested multi-track timelines, keyframes, masks, color grading, audio beat maps, generated media, native waveform/frame inspection or a complete undo/redo action log. Transcript search is exact substring matching rather than semantic visual search. Scene analysis is available only through the existing FFmpeg scene-review module.

Recommended next stages:

1. Add a persistent event/history model with explicit undo/redo for ClipOps project edits.
2. Add named cut versions and platform variants without duplicating source media.
3. Add frame/scene inspection and searchable scene descriptions while keeping all source media local.
4. Add broader agent action coverage only behind explicit confirmation, project locks, and the existing render/approval separation.

Run focused tests:

~~~bash
python -m unittest -v test_clipops_mcp_server
~~~

Then run the repository's complete validation gates listed in AGENTS.md. Real Windows/macOS integration and commercial footage acceptance remain required before release.
