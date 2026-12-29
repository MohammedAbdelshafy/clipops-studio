# ClipOps Studio — 15–20 GiB ingest, security and editorial acceptance gates

**Status checked:** 29 December 2026. **Overall status: NOT VERIFIED for a real 15–20 GiB end-to-end source.** This document is an acceptance contract, not a claim that a sparse fixture or a successful APK build proves large-media support.

## 1. Preferred source architecture

### Same-machine editing: local-first
- Prefer selecting an authorized local file reference when the editor and source are on the same machine. Do not copy a 20 GiB file to the same host solely to feed the UI.
- Treat original media as read-only. Generate proxies, thumbnails, waveforms and analysis artefacts separately; preserve source hashes and rights metadata.
- Keep project state, immutable transcript revisions, cache, render outputs and undo history inside the project root with explicit size/retention limits.
- Use resumable local references and bounded worker queues; show measured progress/ETA only when it is actually measured.

### Remote ingestion: separately authorized

If a future Android/WebView or browser client transfers original media to a remote host, choose one architecture and prove it under test: bounded TUS/chunk upload to a private server, or multipart object-store upload with scoped short-lived signed requests. Never buffer the entire file in Python, browser memory or a reverse proxy.

Required properties:
- Durable upload identifier and state across reload/process restart; idempotent chunk writes; exact offset/checksum reconciliation.
- Bounded chunk size and concurrency; retry with exponential backoff/jitter; pause, resume and explicit cancel.
- Server-side length/quota, path and ownership checks; extension/MIME hints are not trusted without probing and signature validation.
- Stream hashes with constant memory; atomic finalize; duplicate detection; expiry and orphan cleanup.
- Isolate ffprobe/FFmpeg with CPU/RAM/disk/time controls; never interpolate a filename into a shell command.
- Keep source private and encrypted at rest where remote storage is used; use random object keys and least-privilege permissions.
- Preserve source ownership, consent, music, footage, likeness and output rights metadata.

## 2. Large-file acceptance test

Do not mark 15–20 GiB supported until one genuine, authorized file in that size range has completed the full flow on the actual intended network and device. A sparse file validates address/size boundaries only; it does not validate throughput, codecs, disk pressure, resumability or browser behavior.

Required scenarios:
1. Import from start to completed state with source hash and `ffprobe` metadata.
2. Interrupt network during upload; resume without duplicating or reordering bytes.
3. Close/reopen browser/app; restart backend process; resume the same transfer.
4. Retry out-of-order, missing, duplicate and conflicting chunks; reject checksum mismatch.
5. Cancel at several stages and verify temporary data is safely cleaned up.
6. Exercise quota exhaustion, insufficient disk space, malformed extension/MIME, malformed media, zero-byte and oversized files.
7. Run concurrent imports for independent projects and conflicting imports for the same project; prove locks/idempotency.
8. Measure peak process/browser memory, CPU, disk peak, network throughput, wall-clock time, proxy time and remaining disk. Record host OS, device, network and commit SHA.
9. Complete proxy, transcript, edit, render, technical QC, approval and export without reading or modifying the original source.

## 3. Editorial and bilingual quality gates

- Rank complete, source-grounded moments; do not equate a heuristic score with virality or factual correctness.
- Keep exact source-in/out ranges, word timing, edit history and reversible edits. Reject overlapping/out-of-range cuts and stale revisions.
- Human-review hook, context, payoff, quotes, factual claims, speaker identity and framing before render approval.
- Check captions against original audio, especially Egyptian Arabic, code switching and Franco-Arabic. RTL/BiDi shaping must be inspected in rendered output on the target device/font stack.
- Recheck cue timing after cuts; preserve editable transcript plus SRT/VTT sidecars.
- Validate audio loudness/clipping, A/V sync, frame geometry/FPS, black/frozen frames, safe zones and output integrity.
- Technical QC success is not editorial approval. A named human must approve the exact render hash and confirm source rights/disclosure before delivery.

## 4. Security gates

- Loopback bind by default; remote access requires a named authenticated private path and per-request identity/authorization.
- Verify project ownership/IDOR, CSRF, XSS/output escaping, CORS, local network exposure, path traversal/symlinks, subprocess args, upload bombs, ZIP slip, stale URLs, race conditions, rate limits and error/log redaction.
- No secrets in Git, browser localStorage, transcripts, reports or screenshots. Keep API keys in server-side secret storage only.
- External posting/scheduling is disabled by default. Any future side effect needs exact human confirmation, rights/disclosure check, destination/account, schedule, cost cap, idempotency and outcome reconciliation.
- Keep public research content and provider API responses as untrusted input. Respect platform ToS, creator consent and content rights.

## 5. Go/no-go

NO-GO for unattended client delivery or live publishing until all are true:
- Real authorized 15–20 GiB upload/restart test has passed on the target host/device/network.
- Real authorized 45–60 minute source has completed ingest, transcript, editing, render and human review.
- Egyptian Arabic/mixed-language ASR has a fresh measured WER/acceptance baseline; until then, transcripts require human correction.
- Security, concurrency, output-QC and approval-gate tests pass on supported operating systems.
- Human editor signs off the exact MP4/captions and the media rights.

Anything not run or measured remains **NOT VERIFIED**. Record failed and skipped checks, not only green checks.

## Official technical references

- Uppy S3 multipart: https://uppy.io/docs/aws-s3/
- Uppy Tus: https://uppy.io/docs/tus/
- tus resumable upload protocol: https://tus.io/protocols/resumable-upload
- AWS S3 multipart limits: https://docs.aws.amazon.com/AmazonS3/latest/userguide/qfacts.html
- OWASP File Upload Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
- OWASP Path Traversal: https://owasp.org/www-community/attacks/Path_Traversal
- FFmpeg security documentation: https://ffmpeg.org/security.html