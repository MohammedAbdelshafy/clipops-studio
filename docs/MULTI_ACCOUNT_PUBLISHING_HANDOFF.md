# ClipOps Studio — Multi-account publishing handoff

**Implementation and policy review:** 29 December 2026. This is a local browser convenience, not an API publishing integration.

## Current implementation

The Publishing desk is a **manual handoff**, not an API publisher. It lists only clips that are rendered, pass the existing technical QC gate, and have an explicit editorial approval. For each approved clip it provides:

- Multiple destination shortcuts, including multiple accounts on the same platform.
- A separate editable caption per clip and destination.
- Caption-copy controls and a download link for the exact approved MP4.
- An official platform upload/composer link for each destination.
- A local checklist mark that the operator says they posted the item.

Destination labels, caption drafts and checklist marks are stored in that browser's local storage. They are not synced to another browser or device. No platform credentials, passwords, cookies, access tokens or session material are stored. The app treats this storage as untrusted user-controlled input: destination platforms and identifiers are allowlisted, stored object keys are validated, and labels/captions are HTML-escaped before rendering. Local storage is not an authentication or secret store and must never be used for API tokens.

## Important semantics

- Opening an upload link does not publish a post.
- The operator must confirm the intended account inside the platform and complete its upload/review flow.
- "Marked posted by you" is a self-reported checklist state, not confirmation from TikTok, Instagram, Facebook, YouTube or Threads.
- The same MP4 may be used for several authorised destinations, but captions should be adapted to the audience and platform. Respect each platform's content rules, upload limits, rights and disclosure requirements.
- Do not use the feature for fake accounts, fake engagement, ban evasion, bulk account creation or platform automation that simulates human activity.

## Why the TikTok flow is manual-first

TikTok's current Content Posting API requires a registered developer app and explicit creator authorisation for the relevant scope. Its official Content Sharing Guidelines say unaudited API clients are limited to private-view posts and explicitly reject a utility whose purpose is uploading content to accounts managed by the developers or their team. The guidance was checked against TikTok's developer documentation on 29 December 2026 (the guideline page was updated in December 2026).

This private ClipOps workspace is an internal workflow for accounts the operator controls, so it does not call TikTok Direct Post, use the Upload API, or automate the TikTok UI. It opens TikTok's official upload surface and leaves final account choice and publication to the operator. Reconsider any API integration only after reviewing TikTok's then-current eligibility rules, app review/audit and creator-consent requirements.

References:
- [TikTok Content Sharing Guidelines](https://developers.tiktok.com/docs/en/content-sharing-guidelines)
- [TikTok Content Posting API overview](https://developers.tiktok.com/docs/en/content-posting-api-overview)
- [TikTok Direct Post setup and audit](https://developers.tiktok.com/docs/en/content-posting-api-get-started)
- [OWASP HTML5 Security Cheat Sheet — Web Storage](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html)
- [MDN Web Storage API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Storage_API)

## Next integration stage

For genuine API scheduling across owned channels, evaluate an established multi-channel publisher with supported channel authorisation (for example, the connected Postiz integration), confirm the account list and provider-specific scopes, and then add a separately reviewed adapter. API credentials must be supplied through server-side secret storage, never browser local storage. Keep draft mode and exact-post approval as defaults; verify provider status and live post URLs before recording a post as published.
