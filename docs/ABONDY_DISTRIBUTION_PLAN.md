# Distributed Content Factory — Abondy Research & Integration Plan

**Status:** Research branch / design only. No account connections, campaign creation, paid calls, social posting, or deployment have been performed.

## 1. Product objective

Extend ClipOps from a supervised local video-editing desk into a measurable content intelligence and distribution workflow. Support two distinct distribution paths:

1. **Owned-account publishing:** the user's own authorized TikTok, Instagram, Facebook, YouTube and other professional/brand accounts, using each platform's approved API or an authorized scheduling provider.
2. **Opt-in creator distribution:** a third-party network such as Abondy, where independent real people publish campaign content from their own accounts under explicit campaign terms and required sponsorship/advertising disclosures.

These paths must never be conflated in analytics, permissions, costs or user experience.

## 2. What Abondy is — verified product description, not an independent audit

Abondy's published product pages describe a creator/poster network and video-variation service: a brand supplies a source video, the service makes variants, and real people publish versions on their own social accounts. It is not documented as a virtual-phone provider or an Android device-farm controller.

Abondy publishes an API and MCP interface. Its docs list balance/campaign reads, upload/status reads, and a campaign order endpoint. The order action is paid and can initiate external publication. Treat all Abondy marketing claims, network size, delivery speed, results and views thresholds as vendor-reported until verified by an actual low-risk pilot and contract review.

### Public API surface observed during research

- MCP: `https://abondy.com/mcp`
- REST reads: `GET /api/v1/balance`, `GET /api/v1/campaigns`, `GET /api/v1/campaigns/:id`, `GET /api/v1/campaigns/:id/uploads`
- External action: `POST /api/v1/campaigns/:id/orders`
- Docs describe `Idempotency-Key` support, 60 requests/minute, and paginated upload reporting.
- Auth is a bearer key. **Never put that key in Git, a browser bundle, logs, issue descriptions or client-side config.**

### Vendor pricing snapshot (2026-12-21; verify before purchase)

- API: 50 credits per post, 5 credits per generated variation.
- API credit pack shown: USD 250 for 12,500 credits (up to 250 posts before any other usage); larger packs are offered.
- Monthly plans shown: Pro USD 200/month and Ultra USD 1,000/month.
- Credits may expire; confirm the exact expiry/refund terms, taxes, Egypt access, payment options, network geography, content rights, poster compensation, disclosure controls and refund conditions with Abondy in writing.
- No purchase is approved by this plan.

## 3. Evidence and assumptions

### Confirmed from current repository documentation

- ClipOps is currently a local supervised editor / clipping pilot with private media intake, editing, FFmpeg rendering, captions, technical QC and approval-gated exports.
- It does **not** currently provide verified hands-off social publishing, production multi-user accounts or public video hosting.
- Existing documentation contains manual native-platform fallback routes and warns against automatic retry after uncertain publishing outcomes.
- The desktop release audit explicitly marks unattended delivery and automatic publishing as not production-ready.

### Research observations

- Public Abondy Instagram posts and the screenshot creator's public Instagram feed repeat the message “60,000 videos a day.” A third-party public profile feed snapshot showed one such Abondy post at about 2.4k plays and the creator's “60,000/day” reel around 257k plays at the time fetched. These are transient third-party counters, not audited impressions or proof of 60,000 daily posts.
- The exact “60,000” claim is marketing copy and has not been independently validated. Do not convert it into a capacity estimate or a service-level commitment.
- Public trend discovery can surface viral examples and hooks, but a large view count alone is not evidence of why a video performed. Rank candidate outliers against same-creator, same-format, similar-age peer uploads before using them as inspiration.
- Fieldy had no relevant recorded conversations in the accessible account history when searched.

## 4. Architecture

```
Public platform research
  -> source/rights and URL registry
  -> creator/channel baseline + post snapshots
  -> outlier scoring + hook/format annotations
  -> content brief + original variants
  -> ClipOps local editing/rendering/QC
  -> human editorial approval
       -> owned-account publisher adapter (official API/scheduler)
       -> opt-in creator-network adapter (Abondy)
  -> post-level status and analytics ingestion
  -> MBM lead attribution and cost dashboard
```

### Core subsystems

1. **Research collector:** public post metadata, captions/transcripts where permitted, source URL, observed timestamp, platform, creator, publication age, current views/likes/comments/shares. No login bypass, private-data collection, or indiscriminate mass scraping.
2. **Outlier scorer:** views per day plus same-channel median comparison by format and upload-age cohort. Use at least ~8 peers when available; flag smaller baselines. Separate views, plays, unique reach, likes and attributed leads.
3. **Creative variant manager:** source asset rights, source hash, variation ID, edits, hook, caption language, aspect ratio, music/stock licenses, similarity checks and human review.
4. **Approval ledger:** immutable record of the exact render version approved, reviewer, timestamp, accounts/campaign, platforms, disclosure text and approved publishing window.
5. **Distribution adapters:** separate interface for owned accounts and creator-network campaigns. Read-only status sync by default. External publication requires a separate explicit approval.
6. **Analytics:** normalize post IDs, platform, account type, creator consent/contract reference, posted timestamp, status, snapshots, paid credits, verified views, cost per qualified lead and attribution window.
7. **Audit/security:** server-side secrets, least privilege, account/tenant isolation, idempotency, explicit spend caps and manual review for uncertain provider outcomes.

## 5. Abondy adapter — staged permission model

### Phase A — mock/read-only (first implementation)

Implement an adapter interface and mock provider. In live mode, permit only:
- account/API balance read;
- list campaigns;
- campaign details/statistics;
- list upload/post statuses with pagination.

Display that live API mode requires a user-provided secret stored server-side. No network call runs automatically merely because a key exists.

### Phase B — preflight/dry-run order

Create a local order preview that shows:
- campaign ID and source-video/version IDs;
- exact number of posts and platforms/countries;
- estimated credit/USD exposure;
- expected poster/account context where the vendor exposes it;
- content rights/disclosure checks;
- approved max spend and duplicate-prevention key.

Dry-run must not call the order endpoint. No auto-refill, retries that create new orders, or queued dispatch.

### Phase C — external posting (separate approval required)

Only implement after Abondy's current contract, poster network, rights, disclosure, geographic availability, refund policy and account safety are confirmed. Before any order:
- explicit human approval of the exact preview;
- spend cap in USD and credits;
- idempotency key persisted before request;
- one controlled, low-volume campaign;
- webhook signature verification and post-level reconciliation;
- stop switch and manual review on ambiguous results.

Do not implement device/account fingerprint rotation, fake accounts, fake engagement, bulk comments/likes/follows, CAPTCHA bypass or proxy-based evasion.

## 6. Physical devices

A small number of real Android devices may be useful for QA of our own Studio companion and verifying how approved content appears in official apps. They are optional test devices, not social identities or distribution infrastructure.

- Start with one real Android test device connected by USB/ADB.
- Use ADB/Appium only for owned-app QA and repeatable device testing.
- No mass account creation, fake interaction or platform-control evasion.
- An emulator can be used for app regression tests where platform authentication does not require hardware attestation. It is not a reach multiplier.

## 7. Delivery milestones

### M0 — research and architecture (this branch)
- This plan, provider evidence, constraints, cost model and safe boundaries.
- Acceptance: no changes to main, no secrets, no campaign orders, no deployments.

### M1 — content intelligence (local / read-only)
- Ingest an approved set of public URLs and user-owned video assets.
- Record source/rights metadata and snapshot time.
- Score outliers against creator peers and extract opening hook/format notes.
- Acceptance: repeatable JSON/CSV report, provenance links, no media reposting.

### M2 — ClipOps variant and approval ledger
- Produce 2–3 genuinely distinct edits from an authorized source video.
- Bind approvals to exact render hashes; preserve rollback and technical QC.
- Acceptance: a reviewer can inspect each version and its source/rights data before export.

### M3 — own-account publishing adapter (mock then official APIs)
- Begin with export-only schedule CSV and mock dispatch.
- Research current platform APIs and scopes for each intended account type.
- Acceptance: tests for permissions, duplicate prevention, uncertain status, rate limits, retry safety and human approval.

### M4 — Abondy read-only adapter
- Balance/campaign/upload status reads only.
- Server-side bearer key, redacted logs, clear source labels and pagination.
- Acceptance: no order endpoint callable from UI, integration tests with mocked API responses.

### M5 — optional paid creator-network pilot
- Only after written due diligence and explicit approval of price, exact posts, creative, network region and disclosure.
- Acceptance: cost and delivery report reconciles all ordered uploads with posted outcomes and verified attribution.

## 8. Security, privacy and operating rules

- Never commit API keys, OAuth tokens, cookies or user session data.
- Use server-side environment/secret storage only; redact authorization headers and webhook signatures.
- Treat platform content, API responses, captions and URLs as untrusted input.
- Respect copyrights, licenses, platform terms and required paid-partnership/ad disclosures.
- No publishing, spend, outreach, account linking or deployment from a research-only branch.
- Keep private media local unless a named provider, purpose and transfer are explicitly approved.
- Do not describe public-view counts as reach, unique viewers or conversions.
- Preserve `main` and concurrent work; merge only after reviewed PR, tests and approval.

## 9. Open questions to settle before paid or live deployment

1. Which use case is first: MBM agency clients, the clothing-brand campaign, or ClipOps as a product?
2. Which exact brand accounts and which countries should receive owned-account posts?
3. Is the objective broad awareness, qualified inbound leads or direct sales? Success metrics differ.
4. What is the maximum pilot spend the owner is willing to approve? Default is USD 0.
5. Does Abondy support Egyptian brands/posters, regional targeting and written commercial terms suitable for client work?
6. Can the service pass exact post IDs and post-level statistics reliably to our reporting database?
7. Are content rights, music, creator disclosure and re-use of generated variants covered in its contract?

## 10. Immediate next action

Build M1 as a read-only local content-research report inside ClipOps, then implement a mocked Abondy read-only adapter contract. Keep all publishing disabled until the exact campaign and spend have been separately approved.


## 11. Abondy poster-contract risks — must be resolved before any creator-network campaign

The Poster Agreement was fetched from the official site on 2026-12-21 (Version P-1, updated 2026-12-20). It is a material commercial restriction, not a generic opt-in creator network. Review the complete agreement and applicable Brand Terms with qualified counsel before relying on this summary.

Important clauses for MBM:
- **Automatic publishing:** when a poster connects an account and leaves the app enabled, Abondy can automatically publish chosen videos, captions and hashtags within its displayed daily limit. The brand should not assume each poster separately approves every post.
- **Account risk is assigned to the poster:** the agreement expressly says platforms may limit, hide, demonetize, strike, suspend or permanently remove posts/accounts; Abondy disclaims compensation for those impacts. That risk may still affect client reputation and must be explained before participation.
- **Content rights:** supplied videos remain owned by the brand (or Abondy); the poster receives limited permission to allow posting through the service. It is not a broad buyout or a right for MBM to reuse the poster's account, raw content or profile elsewhere.
- **No copying/reuse:** posters must not download, re-upload, remix or closely recreate campaign videos, or train AI on campaign videos/captions/data; restrictions continue for 12 months after the last post for a brand. This is a direct conflict with any plan to harvest the network's output into ClipOps training data or repackage it. Treat Abondy-supplied campaign assets and insights as restricted unless the Brand Terms grant a specific right.
- **Client relationship restriction:** for 12 months after the last post, posters may not offer or accept certain direct paid posting/clipping/distribution work for a brand where the relationship originated through Abondy. This can constrain later direct creator partnerships and MBM margin/contracting.
- **Paid-content disclosure:** the agreement says paid posts are advertisements and refers to applicable law and platform policies. It gives Abondy discretion to select captions and whether to switch on a platform's branded-content label. MBM needs pre-approved, visible disclosure rules, not a vague assumption that a label will always appear.
- **One-account/one-poster:** poster accounts must be personally owned and controlled, not bought, rented, borrowed or shared; no fake accounts; automation, bots, bought engagement, VPN/falsified country and multiple Abondy accounts are listed as fraud or prohibited conduct.
- **No engagement actions:** Abondy says it does not like, comment, follow, or message as a poster. This reinforces that the model is paid posting by real people, not an engagement bot farm.
- **Exit and recourse:** posters can switch off apps or disconnect accounts. Existing posts may remain; recent pay can be reversed when disconnecting in certain circumstances. There is an appeal process with a short 14-day window.
- **Forum and responsibility:** Wyoming law/courts are stated (subject to any mandatory local rights); poster is an independent contractor and responsible for applicable taxes. The agreement includes indemnity exposure for certain breaches.

**Pilot gate:** Before any brand campaign, get written answers from Abondy on poster-country mix, Egyptian poster availability, exact content/music license responsibility, disclosure behavior, poster consent and revocation, takedown speed, post/account restrictions, Brand Terms and creator non-circumvention. Obtain the exact brand-side Terms and privacy/data-processing terms; the poster agreement alone is insufficient.

Source: https://abondy.app/poster-agreement (official Abondy Poster Agreement; full text last updated 2026-12-20).
