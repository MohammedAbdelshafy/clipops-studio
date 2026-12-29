# Distribution research and Abondy evaluation

**Research checked:** 29 December 2026. **Status:** design and due-diligence notes only. No Abondy account, API key, campaign, order, creator agreement, paid spend, external publication or deployment has been created by this work.

## Executive decision

Keep three distinct workflows separate:

1. **Owned-account handoff:** ClipOps now prepares approved MP4s and account-specific captions and opens official upload/composer destinations. A human signs in, chooses the account and presses Publish. The local “posted” mark is self-reported, not platform verification. No platform credentials or auto-post API integration are stored in the browser.
2. **Opt-in creator-network distribution:** a provider such as Abondy connects independent posters to brand campaigns. This is a separate commercial and legal relationship with different content rights, consent, disclosure and account-risk terms. It is not the same thing as publishing to the owner's accounts.
3. **Content intelligence and measurement:** research public posts and authorized source material, create original localized edits, then measure platform-provided analytics and qualified leads. Do not use emulators, GPS/IP/SIM spoofing, fake accounts or synthetic engagement to manufacture country reach.

Default budget remains USD 0. Do not purchase Abondy credits, enable auto top-up, submit an order, connect accounts, sign creator terms or send material to a third party without a separate explicit approval.

## What the current Abondy developer surface shows

Abondy's public developer page describes an API/MCP service for posting videos. The page lists:

- MCP endpoint: `https://abondy.com/mcp` (Bearer-key authentication).
- Read routes for balance, campaigns, campaign detail/statistics and paginated campaign uploads (50 per page).
- An external side-effect route: `POST /api/v1/campaigns/:id/orders`.
- A documented limit of 60 calls per minute and retry handling over a 24-hour window.

These are vendor-published statements, not an independent API audit. The order endpoint can initiate paid external publication; it must never be called by a read-only research workflow. Any future adapter must distinguish read-only requests from paid order creation at the type, route and permission layers.

## Poster Agreement and Brand Terms risk review

Abondy's public Terms and Poster Agreement were checked on 29 December 2026. Both pages state an update date of 20 December 2026. The points below summarize the published text; they are not legal advice or a substitute for reviewing the complete agreement and Brand Terms with counsel.

- **Automatic posting after account connection:** when a poster connects an account and leaves the app enabled, Abondy can choose which supplied video, caption and posting time to use within the product's daily limit. Do not assume a separate approval step for every post.
- **Poster consent and revocation:** posters can switch an app off or disconnect an account, but posts already published may remain. Confirm removal, compensation and reversal procedures in the current terms before a campaign.
- **Personal account control:** the agreement requires each connected account to be personally owned/controlled by one poster; purchased, rented, borrowed, shared or impersonated accounts are prohibited.
- **Platform risk:** the agreement says platforms may limit, hide, demonetize, strike, suspend or permanently remove posts/accounts, and disclaims compensation for those actions.
- **Content use restrictions:** the agreement limits downloading, re-editing, remixing, duplicating, re-posting or closely recreating supplied videos/concepts; it also prohibits using videos, captions or campaign data to train AI models or build datasets. The 12-month post-campaign restrictions are material. Do not ingest Abondy-delivered assets into ClipOps research, training, templates or client reuse unless the signed Brand Terms grant an explicit right.
- **Direct relationship restrictions:** the agreement describes a 12-month restriction on certain direct paid work for a brand where the opportunity came through Abondy. Assess the impact on MBM agency/creator relationships before agreeing.
- **Paid disclosure:** the agreement treats paid posts as advertisements and gives Abondy discretion over captions and platform branded-content labels. Require written disclosure rules and inspect each live post; never assume that a label will always be switched on correctly.
- **No engagement bot behavior:** the agreement says it does not like, comment, follow or message on behalf of posters. Do not build those features or fake engagement.
- **Costs and commercial terms:** prices, credits, expiry, refunds, tax, country eligibility, delivery thresholds and payment/cash-out rules can change. Read the current checkout and executed Brand Terms; do not rely on older pricing screenshots or a stale price table.

Before any paid trial, obtain written confirmation of poster-country coverage (including Egypt, if relevant), creator consent/revocation, exact rights to use the source and variations, music/likeness rights, disclosure responsibility, takedown response, account-risk allocation, API data processing, cancellation/refund rules, non-circumvention and whether the order can be paused or reconciled after an uncertain response.

## Safe architecture

```text
Public research / authorized assets
  -> source URL + rights register + observed timestamp
  -> creator/platform/format baseline
  -> outlier and hook notes (advisory only)
  -> original localized brief and variants
  -> ClipOps edit / transcript / QC
  -> human approval of exact render hash
      -> owner-account manual handoff (current)
      -> separate creator-network adapter (future, not implemented)
  -> post URL and status reconciliation
  -> analytics + qualified lead / cost reporting
```

### Evidence and analytics rules

- Store source URL, platform, creator/public handle where permitted, capture time, publication time if known, format and any platform-provided counters.
- Compare a post with the same creator's comparable format and similar-age posts. Use a baseline of about eight peers where available; label smaller samples as weak evidence.
- Separate views/plays from reach/unique viewers, likes, shares, saves, watch time, audience country and attributable leads. Do not infer geography from an emulator locale or a VPN.
- Describe observed correlations as observations, not causal claims. A large lifetime view count alone does not explain why a post performed.
- Record campaign spend, credits, creator compensation, disclosure, post URL and time of measurement separately from organic/owned-account analytics.

### Staged implementation plan

| Stage | Scope | Gate |
|---|---|---|
| R0 — research | This report; public provider/docs review; no credentials | No order, account link, spend or deployment |
| R1 — read-only content intelligence | User-authorized/public URL registry, provenance, snapshots, peer baselines, local JSON/CSV report | No private-data scraping or platform login bypass |
| R2 — creative and approval ledger | Original variants, rights, exact render hash, reviewer, disclosure and approval window | Human approval before any distribution |
| R3 — owned-account route | Current manual Publishing desk; research official APIs only for eligible use cases | One named account/platform/action approval; no generic automation |
| R4 — provider read-only adapter | Balance/campaign/upload reads with pagination; server-side secret and redacted logs | Tests prove no order endpoint is reachable from UI |
| R5 — optional paid pilot | One low-volume campaign with explicit cost cap, rights, region and creator terms | Separate approval of exact campaign and spend; idempotency and reconciliation |

### External side-effect controls

Any future order operation must require a separate privileged server-side tool, explicit human confirmation of provider, campaign ID, source/variation IDs, post count, countries, disclosures, maximum credits/USD and post window, persisted idempotency before request, rate limiting, a stop switch, and manual reconciliation when the network result is uncertain. A timeout is not permission to submit a new order.

Never implement account farms, fake posters, virtual-phone reach farms, watch/like/comment/follow automation, CAPTCHA bypass, VPN/country falsification or evasion of a platform's API policy.

## Current ClipOps boundary

The current Publishing desk is an export-and-handoff workflow, not an API scheduler. It only surfaces clips that were rendered, passed technical QC and received explicit editorial approval. It stores local destination labels and caption drafts, not credentials. “Marked posted” is a user checklist, not evidence that the platform received or published the post. TikTok's published Content Sharing Guidelines specifically reject internal-only upload utilities for accounts managed by the developer/team; this is another reason not to disguise an internal uploader as a public creator product.

## Official references

- Abondy developer/API page: https://abondy.com/developers
- Abondy Terms (updated 20 December 2026): https://abondy.app/terms
- Abondy Poster Agreement (updated 20 December 2026): https://abondy.app/poster-agreement
- TikTok Content Sharing Guidelines: https://developers.tiktok.com/docs/en/content-sharing-guidelines
- OWASP File Upload Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
- OWASP HTML5 Security / Web Storage: https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html