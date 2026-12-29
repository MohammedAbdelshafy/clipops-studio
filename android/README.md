# ClipOps Studio — Android hybrid build

The launcher opens the **same desktop ClipOps Studio UI inside an Android WebView**, using an owner-authorized private HTTPS backend. The laptop or Cloud Shell host still runs Python, FFmpeg and any local transcription models; the phone is a browser/file-picker client, not a second rendering engine.

## Connection choices

- **Laptop — Tailscale Serve:** use the exact `*.ts.net` HTTPS host and the same tailnet owner login configured in the server's `--tailnet-user` option. The backend checks Serve's `Tailscale-User-Login` identity on every request. Keep ACLs narrow and Funnel disabled.
- **Cloud Shell:** use the exact account-gated `*.cloudshell.dev` preview host. Google sign-in may require Chrome rather than embedded WebView.
- **Other private/browser modes:** the secondary screen retains Microsoft Dev Tunnels and account-gated Cloud Shell through browser Custom Tabs.
- **Pocket:** the native Media3 trim flow remains available offline.

Laptop and cloud project libraries remain independent; no automatic project/media synchronization or failover is provided. The backend binds to loopback only.

## Build

GitHub Actions produces a debug APK and SHA-256 manifest as artifact **ClipOps-Studio-Hybrid-APK**. It runs Kotlin/JUnit unit tests and Gradle build checks, but not an emulator or physical-device test. Application ID: `com.mbm.clipops.studio`; minimum Android API: 29; version code: 5.

Read [the hybrid setup and security contract](../docs/HYBRID_ANDROID_STUDIO.md) and [Android WebView implementation and acceptance notes](../docs/ANDROID_HYBRID_FULL_STUDIO.md).

Do not treat a green APK build as proof of large media upload, long-form editing, WebView login, Arabic ASR or physical codec quality. Those require separate device acceptance.