# ClipOps Studio — Android hybrid setup

**Status:** supervised private test build. The Android launcher opens the same Studio UI served by the laptop/cloud Python + FFmpeg backend inside an Android WebView. This is not a second on-device implementation of every desktop algorithm.

## 1. Recommended laptop path: Tailscale Serve

The backend must already be installed and running on the machine that owns the project files.

1. Install Tailscale on the laptop and Android phone. Sign both into the same trusted tailnet as the exact owner account.
2. Use narrow tailnet ACLs. Tailscale Serve traffic receives identity headers, including `Tailscale-User-Login`; ClipOps checks that value against the exact owner login configured at startup. This works for normal user devices, not tagged devices.
3. On the backend checkout, run:

   `bash START_CLIPOPS_TAILNET.sh device.tailnet.ts.net owner@example.com`

   Replace the host and email with the exact MagicDNS host and owner login. The backend remains bound to `127.0.0.1`.
4. In a second terminal on the same machine/network namespace, run `tailscale serve 8765` and verify the reported HTTPS host matches the one passed to the script.
5. Keep Tailscale Funnel disabled. Serve is tailnet-only; Funnel is the public sharing mode. Never expose the ClipOps port directly to the LAN or public internet.
6. Open ClipOps Studio on Android, enter the exact `https://device.tailnet.ts.net` address under Laptop, and connect. No pairing code is used; the server verifies the signed-in Tailscale identity on every request.

For Windows + WSL2, verify that Tailscale Serve can reach the Studio process in the same network namespace. If Windows-to-WSL localhost forwarding is unreliable, run Serve where the backend's loopback listener is reachable.

## 2. Account-gated Cloud Shell fallback

1. Open Google Cloud Shell in Chrome on Android and authenticate with the intended Google account.
2. Start `bash START_CLIPOPS_CLOUD_SHELL.sh` from the repository.
3. Copy the exact `https://8080-…cloudshell.dev` address printed by Cloud Shell into the Cloud field in ClipOps Studio.
4. If Google sign-in or the Cloud Shell preview is blocked inside WebView, use the **Open Cloud Shell in Chrome** action or the secondary browser-mode screen.

Cloud Shell is session-based and resource-limited. Treat it as a small-file fallback, not persistent compute or a 15–20 GiB processing host.

## 3. Other private/browser modes and offline Pocket

The **Other private modes** action opens the existing secondary Android screen. It retains:
- Microsoft Dev Tunnels with its own account gate and one-time pairing flow, for small tests only.
- Browser-based Cloud Shell access.
- Native Media3 Pocket trimming when no backend is reachable.

Dev Tunnels and the in-app Tailscale WebView are different connection paths; they do not share authentication or project state.

## 4. What the WebView provides

The WebView loads the desktop Studio app and its existing routes: projects, timed transcript, source-moment search, creative review, timeline editing, render queue, human approvals, and approved MP4/SRT/VTT/ZIP downloads. The Android system document picker supplies user-selected content URIs; Android Save As receives approved exports.

The phone does not run the desktop FFmpeg or ASR pipeline. Laptop and Cloud Shell have separate project roots. Switching engines does not synchronize media, transcripts, approvals, jobs or undo history.

## 5. Security and release limits

- Only exact HTTPS Tailscale Serve and Cloud Shell host patterns are accepted; no arbitrary host, port, path, query or fragment is accepted for the saved backend origin.
- WebView file-scheme access is disabled, mixed content is blocked, Safe Browsing is on, and TLS errors are always cancelled.
- External links leave the WebView. No JavaScript bridge to Android native code is exposed.
- File selection uses Android's Storage Access Framework. The manifest requests Internet access only; it does not request camera or broad storage permissions.
- The native export bridge accepts only same-origin approved MP4/SRT/VTT or approved-delivery ZIP paths, streams data to a user-selected destination, blocks redirects and enforces an 8 GiB export cap.
- The server remains loopback-bound. The app does not provision servers, enable Funnel, store platform credentials or publish content.

**Not verified:** physical Samsung/Android device playback, real 15–20 GiB transfer/restart, long-form upload interruption recovery in WebView, Arabic/Franco ASR accuracy, and full 45–60 minute editorial acceptance. Use the desktop local-source lane for large original media until a separate Android large-file acceptance test passes.

## 6. Build and QA

GitHub Actions runs Kotlin/JUnit unit tests and builds a debug APK. The workflow does not boot an emulator or replace physical-device QA. Test on a real Android device before relying on uploads/downloads, WebView file picking, codec playback or Cloud Shell account login.

The debug APK uses application ID `com.mbm.clipops.studio`, version code 5, and is distributed as a test artifact. Debug signing may change between CI runs, so a later debug build may require uninstalling the previous hybrid test build. The Pocket functionality remains reachable inside the app.

## Official developer references

- [Tailscale Serve: ACLs and identity headers](https://tailscale.com/docs/features/tailscale-serve)
- [Tailscale identity](https://tailscale.com/docs/concepts/tailscale-identity)
- [Android WebViewClient: cancel TLS certificate errors](https://developer.android.com/reference/android/webkit/WebViewClient)
- [Android WebChromeClient: user-mediated file chooser](https://developer.android.com/reference/android/webkit/WebChromeClient)
- [Android ADB and device debugging](https://developer.android.com/tools/adb)
- [Cloud Shell web preview](https://docs.cloud.google.com/shell/docs/using-web-preview)