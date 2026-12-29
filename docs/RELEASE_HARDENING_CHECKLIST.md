# ClipOps Studio — release hardening checklist

**Updated:** 29 December 2026. Use this checklist for a current release candidate. It replaces stale branch-specific prompts and old local-worktree assumptions.

## Source and supply chain
- Confirm exact branch, commit, remote and clean working tree; preserve user changes and never force-push.
- Keep original video, private transcripts, rendered client outputs, model weights, caches, secrets and host-specific paths out of the public repository.
- Scan secrets, dependencies, provenance and licenses before importing third-party code. Pin new dependencies and keep license/security notes.
- Treat uploaded files, captions, transcripts, platform content and provider API responses as untrusted input.

## Ingest and processing
- Prefer local-first source references for same-machine work; original media is read-only.
- Remote ingest must be streaming/resumable with bounded memory, quota, integrity checks, safe cleanup and restart behavior.
- Run ffprobe before processing; validate actual streams, duration, dimensions, file signature and size. Restrict FFmpeg resources.
- Keep TUS/chunk upload and export paths separate. Do not reuse a memory-buffered social-publisher upload path for source intake.
- Do not claim 15–20 GiB support without the genuine full-size acceptance test in RC_SYNC_20GB_SECURITY_AND_EDITORIAL_GATES.md.

## Editorial quality
- Candidate proposals are source-grounded and advisory; heuristics are not virality predictions.
- Transcript/caption edits are reversible and revision-guarded; Arabic, dialect, code-switching, Franco-Arabic and timing require review.
- Review actual video/audio, scene transitions, speaker identity, complete meaning, audio sync, caption safe areas and output QC.
- Only explicit human approval of the exact rendered version permits client delivery.

## Security and privacy
- Keep the local server bound to loopback. Any remote access uses a documented private route with per-request identity checks; never enable Tailscale Funnel or a public tunnel by accident.
- WebView TLS errors fail closed; mixed content and unapproved origins are blocked; file selection uses SAF.
- Protect path handling, subprocess args, ZIP extraction, project isolation, CSRF, XSS, CORS, session expiry and log redaction.
- Never store tokens/passwords/cookies in localStorage, Git, docs, test snapshots or project exports.
- No publishing, scheduling, paid API, campaign order, outreach or deployment by default.

## CI and acceptance
- Run focused tests after each slice; then full unit/integration/browser tests where supported.
- Validate the Android manifest/workflow and produce a checksum-manifested APK when relevant.
- Record exact command, environment, commit, test result and artifacts. Do not label a Windows-only pass as Linux/macOS validation.
- Separate code/unit test success from emulator test, physical device QA, real-media acceptance and editorial sign-off.
- Mark every unrun item NOT VERIFIED. Retain logs/screenshots only when sanitized of private data.

## Current explicit not-verified items
- Physical Android WebView/Cloud Shell/Tailscale acceptance on a real handset.
- Real 15–20 GiB source upload/restart on the intended network and device.
- Full authorized 45–60 minute source editorial acceptance.
- Production Egyptian Arabic/Franco ASR accuracy baseline.
- Platform API eligibility and any live creator-network/paid posting pilot.

Do not turn a draft, test fixture, synthetic benchmark or a vendor marketing claim into a production guarantee.