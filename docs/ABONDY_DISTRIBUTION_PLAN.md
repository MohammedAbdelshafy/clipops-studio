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



## Free Regional Reach Lab — Android QA, Creator Distribution and Abondy Replacement

**Research date:** 2026-12-21  
**Implementation stance:** local-first, $0 pilot budget, read-only analytics first, no account farms, no fake engagement, no publication before explicit editorial approval.

### Executive decision

Do not build an emulator swarm intended to simulate US or Egyptian users, watch videos, follow accounts, like/comment, or create fake distribution. That is not a trustworthy growth channel, cannot guarantee recommended geography, and conflicts with platform rules and Abondy's own poster terms.

Build a free **Regional Reach Lab** with three separate lanes:

1. **Android Device QA Lab** — one or two Android Virtual Devices (AVDs) for app compatibility, content preview, UI regression and device screenshots. It does not log into account fleets, create identities or generate views.
2. **Organic Creative Intelligence** — public short-form outlier research, trend scans in US and Egypt, original hooks/angles, content-specific localization and per-channel analytics.
3. **Real Distribution** — owned-account publishing only where the platform and publishing product permit the precise use case; real opt-in creators/posters for regional distribution. No fake accounts or synthetic engagement.

ClipOps remains the editing/review core; connected Metricool and vidIQ integrations are already available for connected-brand analytics/scheduling and YouTube/video intelligence. Do not create a second scheduler or deploy a paid server unless existing local/connected capability is insufficient.

### 1. Abondy reverse-engineering — feature-by-feature

Abondy combines several independent products. Re-create only the capabilities that are useful and contractually portable:

| Abondy capability | Our clean equivalent | Decision |
|---|---|---|
| Brand video intake | ClipOps private media library and source manifest | Build locally |
| AI video variations | ClipOps recipes + licensed AI generation when needed | Build; optional generator |
| Hook/format selection | Public creator outlier research + transcript/visual analysis | Build read-only |
| Campaign brief | MBM campaign/project manifest | Build |
| Poster pool | Opt-in creator/affiliate CRM, with human contracts | Build small verified roster |
| Platform dispatch | Metricool where account/platform is supported; native platform tools otherwise | Reuse connected tools |
| TikTok owned-account upload | Official audited/approved workflow only if eligible; do not assume Direct Post is available for an internal utility | Verify / native manual flow |
| Post-level verification | Post URL + platform-native analytics snapshot | Build |
| Creator payout | Contract/invoice/verified-post ledger | Build transparently |
| Credits and usage | Cost ledger per render, API call, post and creator | Build |
| Country performance | Actual account analytics, location breakdowns, UTM/lead attribution | Build |
| Automated mass posts | Not needed for pilot | Avoid |
| Fake engagement / virtual viewer farm | No compliant business value | Do not build |

#### Abondy brand terms, pricing and risks

Official Brand Terms page last updated 2026-12-17 and Poster Agreement last updated 2026-12-20 were inspected.

- Plans shown: Pro $200/month (12,000 base credits + 2,000 first-month bonus; 250 base posts + 50 bonus); Ultra $1,000/month (50,000 base credits + 25,000 first-month bonus; 1,250 base posts + 625 bonus).
- API pack: $250 for 12,500 credits; $500 for 26,250; $1,000 for 55,000.
- API docs: 50 credits per post, 5 per variation. Monthly plans list 40 credits per post. Plan credits expire at the next monthly allocation; pack credits expire 30 days after purchase; undelivered posts within 72 hours return credits (not cash).
- Optional auto top-up can charge a saved card up to three times/day; keep it disabled. Monthly plans renew automatically until cancelled. Payments are generally non-refundable in cash.
- Brand Terms state platform account risks are borne by users/posters; platforms may limit, demonetize, strike, suspend or delete accounts even if parties believe they complied. The agreement disclaims compensation for these effects.
- Poster accounts must be owned and controlled by their individual owner; accounts may not be purchased, rented, borrowed or shared. Bots, automation, purchased views/engagement, VPN/country falsification and fake accounts are explicitly treated as fraud or forbidden.
- Posts are automatically published to connected poster accounts while the poster app is enabled, subject to daily caps; the brand should not assume a separate approval for every post.
- Paid posts are advertising; required disclosures and branded-content labels need to be pre-agreed and verified.
- Posters cannot reuse campaign videos/data or train AI on them; 12-month restrictions also apply to certain direct brand relationships. This creates meaningful lock-in risk for MBM.
- Before any Abondy purchase, obtain written answers on US/Egypt poster availability and mix, creator consent/revocation, content/music rights, platform account risk, disclosure behavior, client ownership/non-circumvention, takedowns/appeals and data processing.

**Recommendation:** no Abondy subscription or API credits for the pilot. Replicate research, creative generation, controlled publishing, post URL tracking and analytics first. Revisit Abondy only if a client-funded campaign benefits materially from its network and the contract risk is acceptable.

### 2. Free Android virtual-device lab — QA only

#### Best free baseline

- Google Android Studio + Android Emulator/AVD: create one AVD using a Google APIs image. Android's AVD Manager and emulator CLI are the supported route.
- Android SDK Platform Tools (`adb`) for install, screenshot, logcat, screen record and app control.
- Appium server + official UiAutomator2 driver for repeatable UI tests.
- Optional later: DeviceFarmer/STF to present and reserve **actual physical QA devices** in a browser. The old OpenSTF organization is not the active project; development moved to DeviceFarmer. Its coordinator is a test-device lease system, not a social posting engine.
- Optional container CI: Google's Android Emulator Container Scripts, only if a Linux host exposes KVM. It is a test runner, not a free virtual-phone cloud; it consumes host CPU/RAM/disk.
- Genymotion Desktop is secondary; cloud offerings are paid/plan-dependent. Do not assume cloud devices are free.

#### Host allocation

- Existing HP ENVY x360: Intel i7-10510U, 16GB RAM, NVIDIA MX250. Good for one AVD at a time, not dozens of full Android emulators.
- University PC: 64GB RAM but NVIDIA GT 1030; potentially better for a small multi-AVD QA host if hardware virtualization, persistent access and storage are available. Access is intermittent, so do not rely on it as always-on infrastructure.
- Start with exactly **one** emulator. Measure boot time, CPU, RAM, disk and app stability before considering a second.
- Keep SDK/AVD data on a fast drive with at least 30–40GB free for downloads and snapshots. Keep test images out of customer-media folders.
- Verify Intel VT-x/AMD-V and the relevant Hyper-V/WHPX or KVM capability. Do not infer virtualization support from the GPU.

#### Example Ubuntu/WSL2 commands (QA-only)

Install Android command-line tools via Android Studio SDK Manager, accept SDK licenses, install one system image and create an AVD. Google's current documentation points to the Android CLI for AVD lifecycle; the following legacy SDK tools remain documented and useful where already installed.

```bash
sudo apt update
sudo apt install -y openjdk-17-jdk adb

# Run after installing Android SDK command-line tools in $ANDROID_HOME
sdkmanager --licenses
sdkmanager "platform-tools" "emulator" "cmdline-tools;latest" "platforms;android-35" "system-images;android-35;google_apis;x86_64"

# Create a single QA device
avdmanager create avd -n ClipOps_QA_API35 -k "system-images;android-35;google_apis;x86_64"

# Start one emulator
emulator @ClipOps_QA_API35 -no-boot-anim -no-audio

# In another terminal
adb devices
adb shell getprop sys.boot_completed
adb shell screencap -p /sdcard/qa.png
adb pull /sdcard/qa.png ./qa.png
```

For Windows, use Android Studio's SDK Manager/Device Manager or the official Windows command-line tools. WSL2 nested virtualization may not be available in every configuration; use Windows Android Studio to run the emulator if WSL2 cannot access the required hypervisor. Keep ADB on loopback/private networks; never expose ADB to the public internet.

#### Appium test-only bootstrap

With Node.js, JDK and Android SDK configured:

```bash
npm install --global appium
appium driver install uiautomator2
appium driver doctor uiautomator2
appium
```

Bind Appium to loopback for local QA. First test a demo app or ClipOps companion surface. Do not automate TikTok/Instagram/YouTube viewing, likes, follows, comments or account activity.

### 3. US and Egypt reach — legitimate regional model

A video does not acquire a target audience simply because an emulator's IP/GPS is set to a country. The regional lever is content-audience fit and real distribution, not device spoofing.

#### Two separate creative tracks

**US track**
- US English, local vocabulary, relevant pricing/examples/problems and US-specific customer proof.
- US creators/partners and collab posts with clear rights and disclosures.
- Publish primarily on established accounts whose actual analytics already show US audiences.
- Use time zones and posting windows derived from that account's insights, not a universal schedule.
- Country-coded UTM links and landing pages; optimize for qualified leads, not only views.

**Egypt track**
- Egyptian Arabic voiceover and captions, not literal Modern Standard Arabic translation.
- Egypt-specific examples, EGP pricing, local offers, real local footage and presenters.
- Egyptian creators and local collaborations with written consent and usage terms.
- Timing based on account analytics and audience activity.
- Lead capture with properly authorized business channels and consent-aware tracking.

#### Platform routes and caveats

| Platform | Safe route | Critical note |
|---|---|---|
| Instagram | Metricool where the brand/account is validly connected; Meta Graph API for eligible professional accounts | Meta lists a 100 API-published-post limit over a moving 24-hour period. This is an upper bound, not a target. |
| TikTok | TikTok Studio/native creator workflow; only use an API if its exact use case is approved | TikTok's current Direct Post guidelines say a utility to upload to accounts you or your team manage is not acceptable. Unaudited apps may be limited to private posts. Do not disguise an internal uploader as something else. |
| YouTube | YouTube Studio or OAuth-based Data API upload where project permissions allow | Google documents user OAuth for uploads and a default videos.insert quota of 100/day. API verification/restrictions still apply. |
| Facebook Pages | Metricool or authorized Meta Pages API | Keep Page permissions and branded-content disclosure correct. |
| X/Threads/LinkedIn | Existing authorized scheduler/native tools | Keep platform-specific API limits and permissions separate. |

Do not use consumer VPN/proxy rotation, GPS spoofing or SIM impersonation to pretend the content originates in a target country. Do not use emulators for watch/like/follow/share/save/comment automation, mass account creation or fake posters. Recruit real US/Egypt creators and evaluate actual country analytics.

### 4. Content engine — research to measurable reach

1. **Discover:** trend scans by country (US/EG), public outlier posts by platform, creator research and Meta Ad Library. Store source URLs, observed time, publish time and any platform-supplied location metadata.
2. **Benchmark:** compare each post to the same creator's recent posts of the same format and similar age. Prefer views/day and peer median (about eight comparable uploads where available); do not rank only by lifetime views.
3. **Analyze:** opening 0–3 seconds, premise, narrative structure, retention resets, on-screen text, audio, length, CTA and proof. Distinguish observed features from causal claims.
4. **Brief:** create a unique country/language-specific angle, not a copy. Attach fact checks, copyright/music/likeness permission and paid disclosure review.
5. **Produce:** ClipOps recipe, hook options, bilingual captions, framing, subtitles, QC, exact render hash.
6. **Review:** human approval of exact render, copy, disclosure, account, platform, time and market.
7. **Publish:** authorized API or native/scheduler route; one approved post per selected account, not blind mass dispatch.
8. **Measure:** post URL, account, platform, actual audience country breakdown where provided, views vs reach, watch time/retention, saves/shares, qualified leads, attributed revenue, cost and capture time.
9. **Learn:** build a winning-angle library only from content we own or have rights to analyze and reuse.

Priority MBM content verticals:
- Clothing/factory/wholesale: fabric and fit demonstrations, factory BTS, style comparisons, transparent price/value explainers, customer proof with consent, buyer FAQs.
- SMB AI systems: one operational pain per clip, real workflow demos, time saved measured honestly, owner testimonials.
- Wholesaling: deal-analysis education, comps/rehab/buyer FAQ; no fabricated profit or cash claims.
- ClipOps: show actual product behavior, before/after edit tests and transparent workflow.

Do not make generic AI voiceover/stock-footage loops the core. Original footage, evidence and perspective are the defensible advantage.

### 5. Connected tooling — reuse before adding services

- **ClipOps Studio:** existing local-first editing/QC/approval pipeline; distribution workspace/CSV fallback already documented. Keep source rights and exact render approvals attached to assets.
- **Metricool:** connected and installed; inspect Brand Settings and reuse already connected eligible accounts. Start with analytics and scheduled-post inventory; do not publish without exact approval.
- **vidIQ:** installed; use for YouTube/Shorts research, channel/video performance and transcript/creative learning where connected.
- **Firecrawl:** public trend and platform intelligence. The last four high-detail Oriane profile lookups were refused for insufficient credits before any provider executed. Avoid repeated costly default/full queries; use basic 2-credit projections for future narrow lookups and only enrich selected creators.
- **GitHub:** research branch and draft PR #28 already exist. Keep changes separate from `main`.
- **Railway:** one existing project `spectacular-vitality` is available. No new service is necessary for this pilot; do not deploy or incur costs.
- **MadeThis:** connector reports no business scope in this context; do not build a second website/offer for this project.
- **DevMotion:** no projects yet; not required for the pilot because ClipOps owns local rendering.
- **Creative Claw:** installed; optional generator, may consume credits. Do not use until cost is previewed and separately approved.
- **Canva:** connected; useful for static covers/templates if needed.
- **Postiz/Publora:** other connectors exist, but do not add a second scheduler before checking Metricool's existing connection coverage.
- **Floot:** available as a mobile app builder if a companion QA interface is ever justified; not required for emulator installation.

### 6. $0 implementation sequence

**P0 — inventory and safety**
- Check Windows virtualization, Android SDK, adb, emulator, free disk, Java and Node.
- Check whether the 64GB university PC is accessible and has VT-x + a supported hypervisor. Do not treat it as always-on.
- Inspect Metricool brand connections and eligible networks.
- No account sign-in on the AVD, no tokens in Git, no purchase, publication or deployment.

**P1 — one Android test AVD**
- Install SDK Platform Tools, Android Emulator and one Google APIs system image using official SDK Manager.
- Create `ClipOps_QA_API35`.
- Run boot, adb, screenshot, logcat and install/uninstall smoke.
- Record host RAM/disk use and exact commands.
- Acceptance: reliable boot, private ADB, one screenshot/UI smoke test, clean teardown.

**P2 — local Appium smoke**
- Install Appium + UiAutomator2 and run `driver doctor`.
- Test a demo app or ClipOps companion screen.
- Acceptance: test opens app, checks three UI elements and exits; no platform account operations.

**P3 — first six original assets**
- Choose one rights-cleared MBM/clothing-brand source video or create a sample.
- Make three distinct US-English hooks and three Egyptian-Arabic angles (six assets total).
- Render via ClipOps, QC captions/audio/frame safety, hash each deliverable, record source rights.
- Obtain approval of exact outputs before any schedule/publish action.

**P4 — regional distribution pilot**
- Publish via native tools or Metricool only to connected accounts the owner names and expressly approves.
- Recruit 2–3 real, opt-in creator partners per market if feasible, with written consent, deliverables, disclosures, usage rights, territory, payment and post-retention terms.
- Start with one post per approved concept; do not mass-dispatch.
- No paid spend.
- Capture post URL and actual metrics at 24h and 7d.
- Acceptance: actual geography and qualified inquiries are measured, not assumed.

**P5 — scale decision**
Scale a format only if it outperforms its account baseline and drives a measurable conversion signal. If it spikes views but produces no qualified engagement, do not scale. Decide by qualified-lead cost and revenue, not post count.

### 7. Targets — no guarantees

No vendor, emulator, scheduler or model can guarantee one billion views or a ban-proof account. Treat billions as an aspiration, not a forecast. Set a 30-day learning goal:
- six original assets (three US English, three Egyptian Arabic);
- two markets;
- two or three opt-in real creators per market if available;
- 24-hour and seven-day post snapshots;
- views and reach distinguished;
- audience geography recorded only from platform analytics;
- qualified leads and sales tagged by market;
- zero missed disclosures, rights issues, fake engagement or account violations.

### 8. Official documentation and repositories

- Android Virtual Devices: https://developer.android.com/studio/run/managing-avds
- Emulator CLI: https://developer.android.com/studio/run/emulator-commandline
- ADB: https://developer.android.com/tools/adb
- Appium quickstart: https://appium.io/docs/en/latest/quickstart/uiauto2-driver/
- UiAutomator2 driver: https://github.com/appium/appium-uiautomator2-driver
- Google emulator container scripts: https://github.com/google/android-emulator-container-scripts
- DeviceFarmer: https://github.com/DeviceFarmer/stf
- TikTok Direct Post guidelines: https://developers.tiktok.com/doc/content-sharing-guidelines
- TikTok direct post reference: https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
- Meta Instagram Content Publishing: https://developers.facebook.com/docs/instagram-platform/content-publishing/
- YouTube videos.insert: https://developers.google.com/youtube/v3/docs/videos/insert
- YouTube Data API quota: https://developers.google.com/youtube/v3/determine_quota_cost
- Instagram Original Content Guidelines: https://creators.instagram.com/original-content-guidelines
- Abondy Brand Terms: https://abondy.com/terms
- Abondy Poster Agreement: https://abondy.app/poster-agreement

### Immediate implementation task

On the currently available local Windows or WSL2 host, run a read-only hardware/software preflight first. Only after confirming available space and virtualization should the AVD be installed. Do not install to the inaccessible university lab PC or alter existing project/runtime configurations without an actual connected session and explicit verification.


### 9. Live preflight and existing account baseline — December 21, 2026

A read-only Desktop Commander preflight was run against the currently online Windows host **DESKTOP-HMFV0F8**:

| Check | Result | Consequence |
|---|---|---|
| Host | HP ENVY x360 15-dr1xxx, Intel i7-10510U | Existing workstation |
| RAM | 15.8 GB | Keep first AVD to one instance |
| Windows C: free | 9.5 GB | Do not download Android images into Windows system drive |
| Windows CPU firmware virtualization query | Reported false in Win32_Processor | Needs BIOS/Windows administrator-level verification |
| Windows HypervisorPresent | True | A hypervisor is present, but does not prove Android acceleration is ready |
| Ubuntu WSL2 filesystem | 949 GB free | Better SDK storage target |
| WSL2 CPU flags | Intel vmx visible; /dev/kvm exists; system-detect-virt reports WSL | Linux kernel exposes KVM device; verify that emulator can use it before large download |
| Java / Android SDK / adb / emulator / Appium | Not installed in host or WSL Ubuntu | Fresh SDK setup required |
| University lab PC | Offline, last seen ~356 hours ago | Cannot install or run it now |

No packages, Android images, emulators or hypervisor configuration were changed during this preflight. The next safe technical step is an *accelerator capability smoke* from Ubuntu WSL2 and a temporary SDK location on its VHDX. Only after this succeeds should SDK packages/system image be downloaded. Avoid consuming C: storage.

Existing Metricool brand **bigmoeshafy** (brand ID 6985395; timezone Africa/Cairo) has TikTok @moevirals and YouTube channel ID UCknUgK7LEQOoXk_44juSfzw connected. Metrics requested for Dec 14–21, 2026:
- TikTok: 0 published videos / 0 views / 0 likes / 0 comments / 0 shares / 0 reach; country-demographic rows were not returned.
- YouTube: channel's evolution showed 1 subscriber snapshot on several days, and 0 new videos published in the period / 0 video views. Country demographic rows were not returned.
- These are the metrics returned by Metricool for this date range, not a platform account ban or proof of no lifetime activity. No Instagram brand was listed in this Metricool brand response.

Meta's official Instagram Account Insights documentation (updated Dec 17, 2026) provides `follower_demographics_percentage` / `reached_audience_demographics` country breakdowns for eligible professional accounts, but demographic outputs are withheld below 100 followers or below 100 reached accounts during the timeframe; country values are estimates and only top 45 returned. This is the cleanest route to measuring authentic US/Egypt audience mix once an eligible Instagram professional account is connected.

### 10. Next exact technical test

From the existing Ubuntu WSL2 distro, run an emulator capability smoke in this order:
1. Check `/dev/kvm` read/write access under the actual user, `kvm-ok` if available, and Android Emulator acceleration diagnostics after installing only the emulator binary/platform-tools.
2. If usable, put SDK_HOME and AVD_HOME inside the Ubuntu WSL VHDX (not C:) and install one Google APIs x86_64 image.
3. If acceleration fails or performance is poor, stop: use a physical Android handset for QA or ask an administrator to enable supported hypervisor features. Do not spin up multiple slow, unaccelerated AVDs.
4. The university PC remains the next candidate only when it comes online and hardware virtualization is verifiably enabled.


### 11. Second host check and KVM permission gate — December 21, 2026 (continued)

A second read-only check clarified the storage layout and the remaining prerequisite:

- Windows C: has **9.4 GB physically free**. WSL's Ubuntu root filesystem shows 949 GB free inside its virtual disk, but it is backed by the same C: volume (C: mounted at /mnt/c also reports 9.4 GB free). Do not interpret WSL's virtual free capacity as independent physical storage.
- The previously used A: Dev Drive is not currently mounted (A: path not found); do not install to it until it is reattached and verified.
- The only Android-related directory on Windows is C:\Program Files\Android\openjdk\jdk-21.0.8, which provides Java 21. There is no Android Studio, SDK, adb, emulator, or Appium install at the checked paths.
- WSL Ubuntu exposes /dev/kvm as root:kvm with mode 0660, and Intel VT-x is visible. The actual user shafy1 is not in the kvm group, so it cannot read or write /dev/kvm yet.
- A privileged group-change command was prepared and surfaced for explicit Desktop Commander approval. It has not been verified as executed; do not assume KVM access has been granted. After approval, verify id, test -r /dev/kvm, and test -w /dev/kvm in a fresh WSL session.
- An attempted root invocation using usermod without its absolute path failed because WSL could not locate it. The correctly resolved /usr/sbin/usermod -aG kvm shafy1 command is the one awaiting review. No other system changes have been made.

**Current gate:** do not download Android system images or instantiate an emulator until (1) the kvm group change is completed and read/write access is verified, and (2) an independent storage volume is attached or sufficient Windows C: space is recovered. Use one emulator only for QA. The US/Egypt distribution objective remains on the authentic audience track described above.

### 12. Capacity strategy: enough QA devices without fake-engagement infrastructure — December 21, 2026

The phrase “virtual phone farm” must be split into two distinct workloads:

1. **Permitted QA device matrix:** reproduce screen sizes, OS versions, locales, app states, accessibility conditions and ClipOps upload/publishing workflows. This improves product reliability.
2. **Audience growth:** real creators, real viewers, original content, compliant posting and actual platform analytics. Virtual phones must not be used to simulate views, watch time, likes, follows, comments, shares, installs, account identities, geographic presence or platform activity.

#### Capacity recommendation

- **Current HP ENVY (15.8 GB RAM):** one local AVD at a time. Maintain two named configurations (US English / en-US; Egypt Arabic / ar-EG) and switch snapshots or AVD definitions sequentially. Do not run a concurrent multi-emulator cluster on this machine. The local SDK install remains blocked by KVM membership and low physical disk space.
- **Free cloud test matrix:** evaluate Firebase Test Lab Spark for a future Android test harness. Google's current no-cost quota is 10 virtual-device test runs and 5 physical-device test runs per project per day. A test run is not synonymous with one device or a guaranteed concurrency slot: Test Lab runs tests across selected device configurations as a test matrix. Keep all use limited to an actual MBM/ClipOps application and its QA workflows.
- **Android APK identified:** main contains the hybrid `com.mbm.clipops.studio` Android shell. It opens the full Studio through Chrome Custom Tabs against a private laptop/Cloud Shell backend and retains a limited offline Pocket trim workflow; it is not a full native desktop-Studio port. A successful APK build is a prerequisite, not proof that private backend access or full rendering works. The current research branch has added an explicit QA matrix under `android/QA_DEVICE_MATRIX.md`.
- **Future lab host:** the 64 GB university PC is offline and its hardware virtualization, disk and host privileges have not been reverified. When connected, inventory it before allocating 2–4 concurrent QA emulators; capacity is a planning ceiling only, not a verified result.
- **Avoid paid device farms for now:** AWS Device Farm's current one-time 1,000-device-minute trial then lists $0.17/device-minute, so it is not a free recurring farm. Do not create an account, upload code, or activate billing for this pilot.

#### Portability and sunset

Google's Firebase Test Lab deprecation FAQ, updated December 18, 2026, says Test Lab will be supported until September 30, 2027 and is being replaced by Google Cloud Developer Device Platform. Pricing matches Test Lab rates through April 30, 2027; after that pricing changes and billing must be enabled. Keep test definitions, device matrices and result export portable; do not make Firebase-specific orchestration a permanent dependency.

#### Acceptance gates before claiming device-farm readiness

1. At least one legitimate test package/app exists and its owner approves upload to the chosen QA service.
2. Local AVD acceleration check succeeds and there is enough physical free disk (not just virtual filesystem free space).
3. A US/English and Egypt/Arabic locale/device configuration passes a reproducible smoke test.
4. Cloud QA is budget-capped at the no-cost quota and no billing account is enabled without separate approval.
5. QA jobs contain no platform-view generation, account-creation automation, engagement automation or location spoofing.
6. Audience-growth KPIs come from real distribution analytics and qualified conversions, not device activity.

**Business priority:** use device testing only to remove friction in ClipOps. Put the majority of execution capacity into shipping original US/EG content, onboarding opt-in creator partners, publishing to the owner's real accounts, and improving qualified lead conversion.

### 13. Current main-branch app and artifact verification — December 21, 2026

**Main-branch source verified:** `android/README.md` now documents the hybrid Android app `com.mbm.clipops.studio`, which opens the same full Studio UI through Chrome Custom Tabs using owner-only Tailscale Serve or account-gated Google Cloud Shell, and retains the offline Pocket trim backup. It is not a full native port of the desktop editor. `android/app/src/main/AndroidManifest.xml` deliberately has no INTERNET permission; browser authentication is the remote access surface.

**Native build contract verified:** Java 17, Gradle 8.13, AGP 8.11.1, Kotlin 2.2.10, Media3 1.11.1 and AndroidX Browser 1.10.0; min SDK 29 (Android 10); target SDK 35; application ID `com.mbm.clipops.studio`. The Android workflow runs unit tests, builds the debug APK, checks manifest privacy and archive integrity, and uploads `ClipOps-Studio-Hybrid-APK` for 14 days.

**CI evidence:** GitHub Actions run #18 (`44751929699`) on main commit `461f4085a0852ae8998f9df6cef3320e70f1ea90` completed successfully on 2026-11-20. The job steps for unit tests, build, manifest/archive check, and artifact upload all completed successfully. The prior run's artifact ID `14636126551` was subsequently unavailable: the artifact listing for the run and repository now returns zero artifacts, and the download endpoint returned 404. Therefore CI build success is verified historically, but no current APK download is available from that expired run.

**Current GitHub action limitation:** the connected GitHub tools can read workflow runs/artifacts but expose no `workflow_dispatch` action. No new run was started. The Android workflow remains active. Build a fresh APK from the verified main commit using the workflow's `workflow_dispatch` action in GitHub Actions (or a subsequent push/PR path change), then verify the new artifact and SHA-256 before sideloading.

**Local workstation mismatch:** connected `C:\\Projects\\clipops-studio` checkout remains on old review commit `b9fcf66723d4834392e61b02293473b2214e5f60` (`review/clipops-master-recovery-20261120`) and its Android `MainActivity.kt` is Pocket-only. The GitHub main source contains the hybrid Custom Tabs UI. Do not copy main over this checkout or overwrite its parallel worktrees; create a fresh isolated checkout after storage is available.

**Host constraints rechecked December 21:** C: has 9.2 GB physically free; A: is not mounted; no Android SDK, adb, emulator or Java is installed. Windows reports `VirtualizationFirmwareEnabled=False`, `VMMonitorModeExtensions=False`, and `SecondLevelAddressTranslationExtensions=False`; querying optional Windows hypervisor features requires elevation. WSL's `/dev/kvm` is not yet accessible to `shafy1`. Do not install SDK/system images, alter BIOS/Windows features, or change group permissions until the user explicitly approves the required privileged steps, storage is available, and acceleration is verified by `emulator -accel-check`.

**Capacity decision:** use one local accelerated AVD at a time only if the host gate passes. The 64 GB lab PC remains offline. Firebase Test Lab Spark may provide 10 virtual test runs per project per day and 5 physical-device runs per day; Device Streaming is limited to 30 free minutes/project/month. Test Lab is deprecated and scheduled to shut down 2027-09-30; Developer Device Platform needs billing enabled and should not be activated without explicit cost approval. These are QA services, not audience distribution tools.

**Next acceptance sequence:** (1) fresh CI APK from current main; (2) install on owner's Samsung and run private laptop/Cloud Shell browser handoff plus offline trim/export; (3) only then decide if cloud device matrices add coverage; (4) keep audience growth separate, based on genuine US/EG content and real analytics. No installation, billing, Tailscale configuration, app publishing, user-account login or public exposure occurred in this verification pass.


### 14. QA matrix implementation and safe CI trigger — December 21, 2026

Added `android/QA_DEVICE_MATRIX.md` on `research/abondy-distribution` at commit `2aa261f593c8395a5a80e939a26000ac52cc376e`. The document records the actual hybrid app scope, owner Samsung acceptance lane, Firebase Spark limits, en-US/ar-EG UI locale cases, HP storage/acceleration gates, and the offline 64 GB lab-PC contingency. It explicitly excludes virtualized social engagement and regional-account spoofing.

The Android workflow's `pull_request.paths` filter includes `android/**`; the new QA document therefore triggers the existing Android build/test workflow on draft PR #28 without touching `main`. The job uses standard `ubuntu-24.04` hosted runners. GitHub documents these standard runner jobs as free for public repositories. This is a hosted build runner, not a social distribution device farm. Verify the actual run and uploaded APK artifact before treating the build as available.

No AVD, Android SDK, Java, Firebase project, billing account, Tailscale setting or public endpoint was installed or enabled on the HP. The university lab machine remains offline. Firebase Test Lab is still a future no-cost QA option only after a real APK/test package is available; no test matrix was launched and billing was not enabled.



### 15. Four-lane Android emulator smoke matrix — December 21, 2026

Extended `.github/workflows/android-pocket-apk.yml` on the isolated research PR with a four-job matrix: API 29/en-US, API 29/ar-EG, API 35/en-US and API 35/ar-EG. Each job uses its own standard hosted `ubuntu-24.04` VM, verifies the exact APK SHA-256, installs the Android SDK image, requires usable KVM acceleration, creates one disposable AVD, changes the system locale using the Android developer-documented emulator procedure, installs and launches the app, checks key home-screen labels, and uploads screenshot/UI/log evidence. The matrix is capped at four concurrent jobs and uses no third-party emulator action.

This is now the practical no-install/no-local-disk route to four simultaneous **QA** devices. It is not a persistent device farm, does not test real handset hardware codecs, cannot validate the private Tailscale/Cloud Shell backend from the owner-only network, and does not simulate social viewers or geographic audience signals. The current app shell is English-only; the ar-EG lane tests locale/RTL compatibility, not Arabic translation or caption shaping. Those checks still require the connected web Studio and the owner's Samsung.

The matrix is implemented but still needs a completed green run and all four device artifacts before it can be called verified. Keep the Samsung acceptance and future Firebase Spark path as separate layers. No paid action was used and no billing was enabled.

