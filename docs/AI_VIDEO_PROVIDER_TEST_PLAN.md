# AI video provider adapter — test plan

## Contract tests

- Provider unavailable / not configured: request remains local and reports disabled.
- Missing consent, consent=false, or asset set changed after consent: dispatch blocked.
- Consent true but no rights confirmation: dispatch blocked.
- Provider/model does not support selected duration, ratio, references or resolution: validation fails before upload.
- Commercial MAGI-2 Community License selected for commercial context without written permission: hard block before network access.
- MAGI-2 Preview is treated as distinct identity and license; component licenses checked separately.
- Secrets never appear in serialized project, diagnostics, generated manifests, exception strings or UI payloads.
- Same idempotency key: one upstream dispatch; repeated local click returns the original job record.
- Provider timeout after submit: status becomes needs_manual_review; no automatic second submit.
- Unknown provider status: preserve state and ask for reconciliation; do not mark failed or completed.
- Download host not allow-listed, non-HTTPS URL, redirect to private address, oversized file, invalid content type, invalid checksum or ffprobe failure: reject asset.
- Partial download is not imported as an asset.
- Successful download is stored privately with SHA-256 and ffprobe metadata but remains generated_unreviewed.
- Human rejection preserves audit reason and does not delete source footage.
- Accepted generated asset still requires existing render, QC, rights check and exact-output named approval.
- Offline mode and existing free_fallbacks behavior remain unchanged.

## Integration tests

- Run existing backend unit suite with publication disabled and all paid API keys unset.
- Run existing desktop browser smoke on the supported host.
- Run adapter contract tests using a deterministic fake provider; no external network.
- Run a no-provider test and confirm no network calls are attempted.
- Run one external provider smoke only after provider terms, commercial permission, spend limit and per-job data consent are reviewed.
