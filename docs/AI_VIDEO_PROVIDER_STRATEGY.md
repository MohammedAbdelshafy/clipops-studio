# ClipOps optional AI video provider strategy

**Status:** design and evaluation baseline; no provider is enabled by default.
**Scope:** local-first desktop ClipOps; generated media is an optional, review-only source asset.

## Decision

ClipOps should adopt a provider-neutral adapter contract, not a MAGI-2-specific runtime. Hosted APIs are the first evaluation lane. Self-hosting is a later optimization only after rights, hardware, throughput and total-cost evidence justify it.

The current product is a supervised, single-user local review desk. Preserve its existing import → transcript/candidate → edit → render/QC → exact-output approval path. Generated media enters as an unapproved local asset. It never skips source-rights checks, QC or human approval.

## MAGI naming and license gate

Do not treat these releases as interchangeable:

| Distribution | Identity | License / use | ClipOps decision |
|---|---|---|---|
| MAGI-2 Preview | `sandai-org/magi-2-preview`, 114B Preview | Apache-2.0 repository license; 10-second generation described in its README | Candidate for a non-commercial technical sandbox only after dependency and model license checks. Apache on code/repository is not proof every component/weight is Apache. |
| MAGI-2 | `sand-ai/MAGI-2`, 482B | MAGI Model Community License v1.0, released 2026-12-29. Commercial use requires separate written permission. Definition explicitly includes internal evaluation by for-profit organizations, advertising, business content, customer trials and paid services. | **Blocked for MBM/ClipOps commercial work unless written commercial agreement is recorded.** Do not use it for commercial benchmarks, client deliverables or internal business evaluation without that agreement. |

The 482B transformer checkpoint is approximately 965 GB BF16; text encoder is approximately 56 GB plus VAE/decoder/audio components. Sand AI's native inference guide describes 8 GPUs with roughly 240 GB memory each. The full hardware requirement is not a reasonable assumption for the ClipOps laptop.

Upstream references:
- https://huggingface.co/sand-ai/MAGI-2
- https://huggingface.co/sand-ai/MAGI-2/blob/main/LICENSE
- https://github.com/sandai-org/magi-2-preview
- https://github.com/vllm-project/vllm-omni/tree/main/recipes/SandAI

## Serving strategy

1. **Hosted provider API:** first test lane, only with explicit per-job consent and provider-specific commercial/privacy review. No silent upload. Cost, latency, retention, region, training use and deletion obligations must be recorded.
2. **Open-weight self-hosting:** separate lane. vLLM-Omni and SGLang have MAGI-2 serving integrations and quantization/offload paths. Do not infer that any single 80 GB card works; require the exact model, quantization, hardware and runtime recipe, plus measured quality and throughput.
3. **Railway:** not the default GPU model-serving substrate. Current connected Railway project contains an unrelated `n8n-docs` service only. Do not push model weights or customer media there.
4. **Local laptop:** retain local FFmpeg/ASR/edit/QC. Current user machine with MX250/16 GB is not suitable for full 482B MAGI-2 inference.

## Provider adapter contract

The application should depend on a small, typed contract rather than vendor endpoints:

- `capabilities()`: accepted task types, input modalities, duration, size, aspect ratios, output formats, supported regions and commercial eligibility metadata.
- `estimate(request)`: estimated cost and uncertainty; return unknown rather than inventing an estimate.
- `submit(request, idempotency_key)`: create a provider job only after explicit cloud-data consent, provider authorization and commercial-license gate pass.
- `get_status(provider_job_id)`: queued/running/succeeded/failed/unknown.
- `download(provider_job_id, destination)`: validate HTTPS origin, size cap, media type, checksum and ffprobe before import.
- `cancel(provider_job_id)`: best effort; report if unsupported.

Every request includes a provider/model/version, prompt, output shape/duration, reference-asset IDs, optional seed, consent record, rights record and idempotency key. Keep secrets outside project files, logs, manifests and UI state.

## Consent and privacy invariants

- Cloud providers are unavailable by default until explicitly configured.
- Consent is per job and identifies exactly which files, prompt text, audio, faces and reference material leave the device, the provider, purpose, region and retention policy.
- No source path, transcript, face image, voice or video is sent without specific affirmative consent.
- A consent withdrawal blocks future uploads; it cannot imply deletion at an upstream provider. Surface provider deletion procedure and request status.
- On uncertain submission timeout, mark `needs_manual_review`; never blindly retry a non-idempotent provider request.
- Never use customer media for model training unless separate, explicit rights and provider terms authorize that use.

## Generated-asset lifecycle

Generated files are stored in a private project-local generated-assets folder with:
- immutable asset ID, SHA-256, byte size, duration, stream metadata;
- provider/model/version and job/request IDs (not credentials);
- prompt and generation parameters, with an option to redact prompt details;
- cost/currency and latency, or explicit unknown values;
- consent/rights record reference and acquisition timestamp;
- status `generated_unreviewed` until a human accepts it;
- human reviewer, decision, notes and accepted use scope.

A generation is not an approved ClipOps deliverable. Rendering and export still require existing technical QC and named approval of exact bytes.

## Benchmark methodology

Use only media/prompts for which the test operator has rights and which are permitted by the selected model license. For MAGI-2 482B, do not even run an internal for-profit evaluation absent written permission.

For lawful candidates:
1. Freeze a test set of 10–20 briefs across product/fashion, talking-head, scene continuity, reference consistency, Arabic signage/text and voice/audio.
2. Use matched prompt, source references, duration, aspect ratio, target resolution and seed where provider supports it. Record unsupported controls.
3. Run at least 3 generations per prompt/provider where budgets allow. Keep failures and retries; do not cherry-pick only attractive outputs.
4. Blind-randomize outputs for reviewers. Reviewers score: prompt adherence, temporal continuity, identity/reference consistency, motion realism, Arabic/text fidelity, audio/lip-sync, artifact severity and commercial suitability.
5. Record latency (submit-to-complete), cost per attempt, cost per accepted asset, failure rate, regeneration rate and manual correction time.
6. Preserve output hash and ffprobe data; reviewers never see provider labels until scoring closes.
7. Report sample size, confidence/uncertainty, missing data and license constraints. Do not claim one model "beats" all rivals from a preference percentage.

### Required scorecard

| Dimension | Measurement |
|---|---|
| Prompt / brief adherence | Blinded reviewer score 1–5 with reason |
| Temporal continuity | Blinded reviewer score 1–5; major artifact count |
| Identity / reference consistency | Blinded reviewer score 1–5 |
| Motion realism | Blinded reviewer score 1–5 |
| Audio / lip-sync | Blinded reviewer score 1–5 or N/A |
| Arabic / on-screen text | Exact text accuracy and reviewer score |
| Technical validity | ffprobe success, dimensions, fps, duration, audio streams, decode |
| Reliability | Success/failed/unknown count, retries and manual recovery |
| Economics | Cost per attempt, accepted asset and usable minute |
| Workflow speed | p50/p95 generation latency and editor correction minutes |

No aggregate score should conceal a critical failure (invalid license, privacy violation, broken file, fabricated text, or disallowed content). Those are hard blockers.

## Rollout gates

- G0: provider/license catalog and adapter contract reviewed.
- G1: consent, secret boundary, idempotency and uncertain-job recovery tests pass.
- G2: non-commercial lawful sample set benchmarked; commercial license status independently verified for intended use.
- G3: generated assets imported as unapproved; full QC/approval chain passes.
- G4: only then consider enabling a provider in a signed desktop build.
- G5: only after volume and cost data, evaluate dedicated GPU infrastructure.

## Explicit non-goals

No auto-publishing, DM/email outreach, public media hosting, multi-tenant accounts, GPU purchases/rentals, model weight bundling, unattended cloud upload or commercial MAGI-2 use without written rights.
