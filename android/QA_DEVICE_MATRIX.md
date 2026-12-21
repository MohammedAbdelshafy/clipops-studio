# Android QA Device Matrix

Status date: 2026-12-21

## Purpose and safety boundary

This matrix is for compatibility, localization, media handling, authentication handoff and regression testing of the ClipOps Android app. It is **not** a social-media audience simulator.

Do not use emulators, virtual SIMs, proxies, GPS overrides, cloned identities or automated app sessions to manufacture views, watch time, likes, comments, follows, installs or regional platform activity. Changing Android locale for UI testing does not establish a real US or Egyptian audience. Regional reach must come from real viewers, creator partners, original localized content, compliant publishing and platform analytics.

## What this APK actually tests

The current app is a hybrid shell with application ID `com.mbm.clipops.studio` (Android 10 / API 29 minimum). It opens the desktop Studio in Chrome Custom Tabs through the owner's private HTTPS laptop endpoint or account-gated Cloud Shell. It retains a limited offline Pocket trim workflow.

The complete desktop editor is not ported into the APK. A successful build or emulator install does not prove the private backend, Tailscale access, Cloud Shell authentication, large-file upload, rendering endurance or real-device codecs. The Android manifest intentionally does not request broad Internet access; the browser handoff is the remote access surface.

## Recommended QA matrix

| Lane | Device capacity | OS / locale coverage | What it verifies | Gate |
|---|---:|---|---|---|
| Owner's Samsung handset | 1 physical device | Installed Android version; test `en-US` and `ar-EG` language/region settings | Actual install, Chrome Custom Tabs, file picker, download/export, real-device codecs and offline trim; the native shell is currently English-only, so Arabic shaping must be checked in the connected web Studio | Primary acceptance device; record exact model and OS at test time |
| GitHub Actions hosted emulator matrix | 4 ephemeral emulators in parallel | API 29 and API 35, each with `en-US` and `ar-EG` system locale | APK hash verification, install, launch, native home-screen text checks, UI hierarchy, screenshot and log capture | Implemented in the PR workflow; hosted jobs are disposable and are not a persistent fleet |

The hosted matrix sets each locale at emulator startup and uses a bounded boot wait. A runner that cannot start or boot an emulator fails with captured emulator/logcat diagnostics instead of remaining indefinitely in an ADB wait.
| Firebase Test Lab Spark | Up to 10 virtual-device test runs/day per project | Choose supported API 29 minimum plus a current supported API; run separate `en-US` and `ar-EG` locale cases where supported | Repeatable install/startup, layout, orientation, locale and offline-path smoke tests | Future optional lane only; keep Spark and do not enable billing |
| HP ENVY local AVD | 1 at a time, **not ready** | One `en-US` and one `ar-EG` AVD definition, run sequentially | Fast local UI regression after hardware acceleration and storage gates pass | Do not install yet: only 9.2 GB free on C:; Windows currently reports virtualization firmware disabled; no SDK/emulator installed |
| 64 GB university PC | Planning target: 2–4 concurrent AVDs, **unverified** | Same API/locale matrix, expanded only after a one-device baseline | Parallel regression once hardware, disk, host OS and temperature/performance are measured | Device currently offline; inventory it before installing anything |

The Spark quota is counted as test runs, not as a promise of ten simultaneously running phones. Each selected device configuration consumes test capacity. A test matrix is QA execution only, never distribution.

## Build and test workflow

1. Build from the reviewed branch/commit with the existing `.github/workflows/android-pocket-apk.yml` workflow. The workflow runs Java 17, Gradle 8.13, Android unit tests, APK assembly, manifest/privacy checks, archive validation and SHA-256 generation.
2. Install the resulting debug APK on the owner's Samsung. Verify package ID, version, launch, Custom Tabs, offline Pocket trim, export/download and Arabic shaping. Do not connect a real social account during the first smoke test.
3. Use Firebase Test Lab only for repeatable app QA. Keep the project on the no-cost Spark plan; do not attach a billing account or switch to Blaze. Save the matrix definition and test-result exports in a provider-neutral format so the workflow can move to another device-testing service.
4. Test private laptop and Cloud Shell handoff separately on the owner's real device. Do not expose a private Tailscale Serve endpoint publicly to make a cloud farm reach it.
5. Run the local HP AVD only when all gates below pass. Start with one emulator; measure RAM, CPU, disk and test stability before considering a second.
6. Bring the lab PC online and inventory OS edition, CPU virtualization, RAM, free physical disk, GPU, and policy/permission constraints before allocating 2–4 emulators.

## Local acceleration and storage gates

Before downloading images or creating an AVD:

- Windows firmware virtualization must be enabled in BIOS/UEFI and verified from Windows.
- Verify Windows Hypervisor Platform availability and run `emulator -accel-check`; proceed only when the selected hypervisor is reported usable.
- Do not assume WSL2 KVM is available merely because `/dev/kvm` exists; the executing user must have verified read/write permission.
- Use a practical pilot guardrail of at least 30 GB free physical disk on the target volume before installing Android Studio/SDK images and retaining Gradle caches.
- Confirm image architecture matches the host CPU, and start with one AVD.

Current HP preflight (2026-12-21): Windows 11 Home, Intel i7-10510U, 15.8 GB RAM, C: 9.2 GB free, virtualization firmware reported disabled, Android SDK/adb/emulator/Java missing. No install or privileged system change has been made.

## Regional test cases: locale is not geography

Use locale settings to test operating-system configuration and RTL compatibility only. The current native `MainActivity.kt` builds English text in code and contains no Arabic string-resource set; the emulator matrix does not claim that the native shell is translated. Arabic text shaping and native/web copy should be accepted separately in the connected web Studio on the owner's Samsung.

- `en-US`: English copy, date/number formatting, subtitle line breaks and LTR layout.
- `ar-EG`: system locale and RTL compatibility in the emulator; Arabic copy, shaping, punctuation, numerals and caption rendering must be validated separately in the connected web Studio on the real handset.

Do not alter GPS, IP, SIM identity or platform account region. For authentic US/Egypt distribution, compare platform-provided audience-country and reach analytics, use locally relevant editorial hooks, and collaborate with genuine creators/viewers in each target market.

## No-cost service limits and portability

Firebase Test Lab Spark currently lists up to 10 virtual-device and 5 physical-device test runs per project per day. Android Device Streaming has a separate 30-minute no-cost monthly allowance. These quotas are project-wide and shared by testing APIs. Test Lab is scheduled for retirement on 2027-09-30, so keep tests, device selections and result exports portable. Do not enable Google Cloud billing or adopt a paid replacement without a separate budget approval.

GitHub Actions uses standard `ubuntu-24.04` runners for the public-repo APK build plus four isolated Android emulator jobs. GitHub documents standard hosted runner usage as free for public repositories. Each matrix job is a fresh, temporary Android QA device; this is not a persistent phone fleet and does not produce social views or engagement.

## Acceptance gates

A QA lane is ready only when:

1. The exact APK, source commit, package ID and SHA-256 are recorded.
2. Unit tests and APK archive/manifest checks pass.
3. The physical Samsung smoke test passes for both required locales.
4. Any cloud test run is a real application test, stays within the Spark quota and uses no billing-enabled plan.
5. Local emulators pass an acceleration check and a storage preflight.
6. All failures and test results are retained with device model, API level, locale, app version and commit SHA.
7. No test automation interacts with social platforms to generate engagement or impersonate regional users.

## Official references

- Android Emulator acceleration: https://developer.android.com/studio/run/emulator-acceleration
- Firebase Test Lab quotas and pricing: https://firebase.google.com/docs/test-lab/usage-quotas-pricing
- Firebase Test Lab troubleshooting/FAQ: https://firebase.google.com/docs/test-lab/troubleshooting
- GitHub-hosted runners: https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- GitHub Actions billing: https://docs.github.com/en/billing/concepts/product-billing/github-actions
- ClipOps hybrid Android implementation: https://github.com/MohammedAbdelshafy/clipops-studio/tree/main/android


Latest harness note (2026-12-21): shell interpolation in the emulator launch command is now verified to expand API level and locale variables before AVD launch. 