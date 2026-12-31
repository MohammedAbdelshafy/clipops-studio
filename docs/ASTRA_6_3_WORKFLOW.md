# Astra 6.3 — ClipOps workflow

This is a deterministic, local specialist workflow layered on the existing ClipOps review desk.
It deliberately reuses `clipops_creative_review.py`, `clipops_moments.py` and
`clipops_skill_checks.py`. It does not create a parallel media pipeline.

## Run in Studio or from the command line

In the desktop app, open a project with an immutable timed transcript and choose **Tools → Astra 6.3 review**. Studio saves Markdown and JSON report artifacts under that project's private `.clipops-tools/astra-reports/` folder. This adds review artifacts only; it does not alter `project.json`, the transcript revision or the timeline. The action does not call a model, render, approve or publish. The command-line form continues to write to a new output folder outside the project directory.

For a command-line run, use a private test or project folder:

```powershell
python clipops_astra_workflow.py "C:\\private\\clipops-projects\\PROJECT_ID" --generated-count 5 --out "C:\\private\\astra-reports\\PROJECT_ID"
```

Both entry points require the existing immutable timed transcript. The workflow reads the project's
`project.json` and transcript revision, checks source duration and candidate bounds,
reviews stored candidates, optionally adds non-overlapping heuristic transcript windows,
checks verbatim quotes and structural transcript risks, then writes JSON and Markdown
reports to a new/empty output folder **outside** the project. Linked project roots,
project state, transcript revisions and output directories are rejected; report files
must not be placed inside the project or overwrite an existing report.

For a transcript-free visual-only project, continue using ClipOps' existing visual-only
workflow; this tool does not invent speech, quotes or timestamps.

## How ranking works

Candidates are sorted by the number of structural checks verifiable from project metadata
and timed transcript, then by the complete count of unresolved checks and the original/heuristic
candidate score. The report distinguishes `not_verified` from explicit `needs_review` checks.
The report labels heuristic proposals separately. These are workflow
priorities only—not viral probabilities, view predictions, creative acceptance or
business results.

Every candidate keeps its exact source range, timed verbatim hook and quote bank, warning
list, evidence checks and explicit human-review checklist. Visual story context, audio
quality, speaker identity, claims, consent, rights and platform framing are marked as
human work. The tool never edits, renders, approves, uploads or publishes.

## Developer architecture notes

The present execution path remains offline and deterministic so that paid-model failure,
quota and credential availability cannot affect the free local editing workflow.

A future OpenAI Agents SDK specialist can wrap this module as a narrow read-only tool,
with input/output guardrails, tracing and no media filesystem write access by default:
https://openai.github.io/openai-agents-python/
https://openai.github.io/openai-agents-python/guardrails/

A future Google ADK / Gemini function-calling adapter must treat tool calls as untrusted
requests. The application—not the model—must validate arguments, authenticate and authorize
every action, enforce the project boundary, and require explicit human confirmation before
any high-consequence side effect:
https://google.github.io/adk-docs/
https://ai.google.dev/gemini-api/docs/interactions

No OpenAI or Google API call is made by this workflow. Do not pass private video, transcript,
customer records or API keys to a hosted model without an explicitly approved data-flow,
retention and cost review.
