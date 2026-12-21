# ClipOps Studio — Multi-account publishing handoff

## Current implementation

The Publishing desk is a **manual handoff**, not an API publisher. It lists only clips that are rendered, pass the existing technical QC gate, and have an explicit editorial approval. For each approved clip it provides:

- Multiple destination shortcuts, including multiple accounts on the same platform.
- A separate editable caption per clip and destination.
- Caption-copy controls and a download link for the exact approved MP4.
- An official platform upload/composer link for each destination.
- A local checklist mark that the operator says they posted the item.

Destination labels, caption drafts and checklist marks are stored in that browser's local storage. They are not synced to another browser or device. No platform credentials, passwords, cookies, access tokens or session material are stored.

## Important semantics

- Opening an upload link does not publish a post.
- The operator must confirm the intended account inside the platform and complete its upload/review flow.
- "Marked posted by you" is a self-reported checklist state, not confirmation from TikTok, Instagram, Facebook, YouTube or Threads.
- The same MP4 may be used for several authorised destinations, but captions should be adapted to the audience and platform. Respect each platform's content rules, upload limits, rights and disclosure requirements.
- Do not use the feature for fake accounts, fake engagement, ban evasion, bulk account creation or platform automation that simulates human activity.

## Why the TikTok flow is manual-first

TikTok's Content Posting API requires a registered developer app, product configuration, approved scopes and each creator's authorisation. Until audit approval, direct posts are restricted to private viewing. TikTok's published guidance also says an internal-only utility built solely to upload to accounts managed by its developers/team is not an acceptable Direct Post use case.

Therefore this private ClipOps workspace does not attempt to call TikTok Direct Post or automate the TikTok UI. It opens TikTok's upload page and leaves the final account choice and publication action to the operator.

## Next integration stage

For genuine API scheduling across owned channels, evaluate an established multi-channel publisher with supported channel authorisation (for example, the connected Postiz integration), confirm the account list and provider-specific scopes, and then add a separately reviewed adapter. API credentials must be supplied through server-side secret storage, never browser local storage. Keep draft mode and exact-post approval as defaults; verify provider status and live post URLs before recording a post as published.
