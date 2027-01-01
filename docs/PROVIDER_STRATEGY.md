# ClipOps provider strategy — free-first boundaries

Status reviewed: 31 December 2026. Re-check provider pricing, limits, acceptable-use rules and account state before any deployment.

## Default architecture

Keep media ingest, transcription, timeline edits, rendering, QC, frame caching and approval local on the desktop. Keep original footage, transcripts, exports and user-selected local models under each machine's private ClipOps root.

Use the Git repository for source-code distribution. Use the daily social-intelligence task and the optional local export importer for intelligence. A cloud provider is not required for the editor to run.

## Provider fit

| Provider | Free capability verified | Appropriate use | ClipOps decision |
|---|---|---|---|
| Ollama + Qwen3.5-4B | Local model weights are free to download; around 3.3–4.0 GB for the published 4B quantized Ollama build. Runtime consumes the host's RAM/CPU. | Private transcript-grounded hooks, titles and visual beat proposals on each desktop. | Default local AI provider; loopback only. No hosted fallback. |
| GitHub | Public repository and public Actions release-gate workflow. | Source distribution, reviews, CI, checksum-manifested test builds. | Source of truth for app code. Does not sync project footage or local model files. |
| Cloudflare Workers Free | 100,000 requests/day and 10 ms CPU/request. | Lightweight metadata API, health endpoint, landing-page utilities or small webhook receivers. | Optional future control plane only. Never run FFmpeg/video inference in a Worker. |
| Cloudflare D1 Free | 5 million rows read/day, 100,000 rows written/day, 5 GB total storage and up to 10 databases. | Small account/workflow metadata, opt-in settings or small analytics indexes. | Optional; do not store source videos or transcripts by default. |
| Cloudflare R2 Free | 10 GB-month Standard storage, 1 million Class A requests/month, 10 million Class B requests/month; internet egress is free. | Small public assets, thumbnails or explicitly opted-in delivery artifacts. | Not a shared source-video library. The 10 GB free storage ceiling is too small for routine 15–20 GB source footage. |
| Zapier Free | 100 tasks/month, two-step Classic Zaps and 15-minute polling. | One or two low-volume notifications, if a workflow already uses Zapier. | Not the orchestration backbone for multi-platform daily intelligence or high-volume outreach. |
| OpenRouter free variants | `$0` model endpoints exist, generally 20 requests/minute and 50 requests/day on the free tier. | Public, non-confidential experimentation with carefully selected free endpoints. | Not the default for ClipOps project data. Keep voice, face, customer footage, transcripts and private work local. No paid fallback or automatic credits. |
| Hugging Face | Public model-card and weight discovery; open-weight files can be downloaded without inference spend when ungated. | Model discovery, license review and local downloads. | Use official model cards and publisher-hosted weights; verify each quantization repository's provenance. |
| NVIDIA | NVIDIA Skills catalog search found NVFLARE training-conversion skills, not a local inference feature applicable to this Intel-UHD laptop. | GPU acceleration on a future supported NVIDIA workstation. | No CUDA dependency on the current integrated-graphics machine. |
| Metricool / ClippingAlpha | Existing connected account integrations provide authorized account metrics and marketplace opportunity lookup. | Read-only account metrics and opportunity intelligence. | Use existing connections; don't join campaigns or change accounts automatically. |

## Exact limits and risks

- Workers free execution is deliberately short (10 ms CPU/request). It is not a long-running video processor.
- R2's 10 GB free storage allowance is monthly, not a permanent unlimited video bucket. Paid overages can apply if usage exceeds allowances or non-free storage classes are selected.
- D1 has bounded daily query/read/write and total storage limits. Don't design a large media or event warehouse around the free tier.
- Zapier task counts are consumed by actions/tasks; a successful automation can exhaust 100 monthly tasks quickly. Free Zaps are two-step, and polling triggers can be delayed by up to 15 minutes.
- OpenRouter free model availability and rate limits are provider-dependent. A `:free` model ID or `openrouter/free` router is necessary to avoid accidentally selecting a paid endpoint. Free routing is not a privacy guarantee; provider-specific terms still apply.
- A model being listed as Apache-2.0/open-weight does not make a third-party hosted inference endpoint private.

## No-cost implementation recommendation

1. Keep the desktop application completely functional with no cloud credentials.
2. Use local Ollama Qwen3.5-4B for private creative suggestions. Install the same model separately on each computer.
3. Keep the existing daily social intelligence automation for platform/product/news research; use Metricool/ClippingAlpha through existing read-only connectors.
4. Use the built-in CSV/JSON importer for first-party analytics exports and local reports.
5. Use GitHub's public feature branch, checks and packaged test build for Moe's source-code updates.
6. Consider Workers/D1 only if a real metadata, account or webhook requirement appears. Consider R2 only for small, explicitly opted-in non-source assets.

## Sources

- [Zapier Free plan](https://help.zapier.com/hc/en-us/articles/32337438839565-What-s-included-in-Zapier-s-Free-plan)
- [Zapier pricing](https://zapier.com/pricing)
- [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)
- [Cloudflare D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/)
- [Cloudflare D1 limits](https://developers.cloudflare.com/d1/platform/limits/)
- [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/)
- [OpenRouter free models](https://openrouter.ai/collections/free-models/)
- [OpenRouter free variant documentation](https://openrouter.ai/docs/guides/routing/model-variants/free)
- [Qwen3.5-4B official Hugging Face model card](https://huggingface.co/Qwen/Qwen3.5-4B)
- [Ollama Qwen3.5 model library](https://ollama.com/library/qwen3.5)