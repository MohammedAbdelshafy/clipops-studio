# Android QA device matrix

**Status date:** 29 December 2026. **Purpose:** compatibility, localization, authentication and media workflow testing for the ClipOps Android client. This is not a social-media audience simulator or a distribution device farm.

## Current app and CI state

The current APK (application ID `com.mbm.clipops.studio`, min API 29, version code 5) opens the desktop Studio UI in an Android WebView using a selected private HTTPS backend. The backend runs Python, FFmpeg and any local ASR models. The native Media3 Pocket trim path remains available offline and the secondary screen retains Dev Tunnels / Cloud Shell browser routes.

PR #34's Android workflow builds with Java 17, Gradle 8.13 and Android SDK platform 36. It runs Kotlin/JUnit unit tests and `assembleDebug`, checks manifest privacy/HTTPS invariants and emits a SHA-256 manifest. **It does not currently boot an emulator or run instrumentation tests.** A green APK build is not proof of physical-device authentication, codec behavior or large-file transfer.

## Recommended acceptance matrix

| Lane | Status | What it should verify | Gate |
|---|---|---|---|
| Kotlin/JUnit + APK CI | Implemented; PR #34 Android workflow passed | Endpoint allowlist, mixed video/transcript MIME selection, manifest and package, APK archive/hash | Required on code changes |
| Owner's physical Android handset | Not yet verified | Install/update, WebView, exact Tailscale owner auth, Cloud Shell browser fallback, mixed MP4+JSON/SRT/VTT picker, approved downloads, offline Pocket, portrait/landscape, actual system locale | Required before declaring device-ready |
| One ephemeral Android emulator | Optional future lane; not in current workflow | Launcher starts, home UI, basic view sizing, non-authenticated controls, app install/uninstall | Use only after CI/time/cost review; never emulate social accounts |
| Local AVD on development workstation | Not verified | One-device smoke only after Android SDK, hypervisor acceleration and free disk are checked | Do not install images until a safe storage/acceleration preflight passes |
| Managed device testing service | Not selected | Physical device variants/OS coverage | Requires separate review of quotas, billing, privacy and service retirement |

## Physical-device test plan

1. Install the exact APK artifact and record commit SHA, APK SHA-256, package ID, device model and Android version.
2. Sign the Android device into the same Tailscale tailnet as the configured owner. Confirm the matching `Tailscale-User-Login` succeeds and a different account receives HTTP 403.
3. Confirm Cloud Shell sign-in works in the embedded view or use the documented Chrome/Custom Tabs fallback. Verify Dev Tunnels remains a separate authenticated route.
4. From Studio import, select a video plus a JSON/SRT/VTT transcript with the system document picker. Confirm no camera, microphone or broad storage permission is requested.
5. Run a small, authorized upload; interrupt Wi-Fi/mobile data and test resume after app backgrounding and backend restart. Verify no duplicate project or partial success state.
6. Download only approved MP4/SRT/VTT/ZIP output through Android Save As. Confirm unapproved paths, external hosts and redirects are blocked.
7. Test `en-US` and `ar-EG` system locales for layout/RTL compatibility, but validate Arabic captions and shaping against the actual source in Studio. Device locale does not prove regional reach.
8. Record failures with exact app/OS versions, logs and screenshots. Do not sign into real social accounts for first smoke testing.

## Emulator policy and managed test services

An emulator is appropriate for app regression, layout, orientation and controlled locale checks. It is not a real user, real SIM or real audience. Do not use emulators, virtual SIMs, proxies, GPS overrides, cloned identities or automated sessions to generate views, watch time, installs, follows, likes, comments or country-targeted engagement.

Android's current command-line documentation describes `android emulator create`, `list`, `start` and `stop`; use supported SDK tooling rather than copying stale `avdmanager` scripts. A single AVD is enough for an initial UI smoke.

Firebase Test Lab's current public quota documentation lists, on Spark, up to 10 virtual-device and 5 physical-device test runs per project per day. Android Device Streaming has a separate 30 free minutes per project per month. Google states Firebase Test Lab will stop supporting test executions after 30 September 2027 and points users to the Developer Device Platform, which requires a billing-enabled project. Do not select that replacement or enable billing without a separate budget decision.

## Acceptance limits

- No physical handset session has yet been recorded for the current WebView build.
- No real 15–20 GiB Android transfer/restart test has been run.
- No one-hour authorized source has been reviewed end-to-end on Android.
- No Egyptian Arabic/Franco ASR accuracy claim is established by this matrix.
- No emulator job is currently part of the Android CI workflow.

## Official references

- Android Emulator CLI: https://developer.android.com/tools/agents/android-cli/commands/emulator
- Android ADB: https://developer.android.com/tools/adb
- Firebase Test Lab quotas: https://firebase.google.com/docs/test-lab/usage-quotas-pricing
- Firebase Test Lab deprecation: https://firebase.google.com/docs/test-lab/migrate-faq
- Tailscale Serve: https://tailscale.com/docs/features/tailscale-serve
- WebView security guidance: https://developer.android.com/privacy-and-security/security-best-practices#webview