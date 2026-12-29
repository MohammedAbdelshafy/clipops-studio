# Android full-Studio WebView — implementation and security notes

**Implementation baseline:** ClipOps Studio `main`, 29 December 2026. This Android module is a browser client for the existing Python/FFmpeg service. The native Media3 Pocket trim screen remains a separate offline path.

## Runtime architecture

- `StudioActivity` owns the WebView and the explicit Laptop / Cloud Shell engine selection. It does not start, provision or synchronize backends.
- `StudioEndpoint` accepts only a clean HTTPS Tailscale Serve host (`device.tailnet.ts.net`) or exact Cloud Shell preview host (`8080-….cloudshell.dev`). Explicit ports, credentials, paths, query strings, fragments, arbitrary DNS suffixes and extra host labels are rejected.
- Tailscale authentication is performed by the current backend, not by Android. The backend only grants the Studio session after Tailscale Serve supplies the configured `Tailscale-User-Login` owner identity. Tailscale ACLs and owner identity must be configured on the backend. Normal user devices are supported; do not assume tagged devices receive the same identity headers.
- Cloud Shell remains the Google-account-gated browser preview path. Laptop and Cloud Shell remain separate project roots.
- The Internet permission is required for the private HTTPS WebView and approved-export streaming. No camera, contacts, microphone or broad storage permission is requested.

## WebView security decisions

- JavaScript is enabled only because the existing Studio application uses it. No `addJavascriptInterface` bridge is exposed to native Android code.
- `allowFileAccess=false`; file-URL cross-origin access is disabled; mixed content is `MIXED_CONTENT_NEVER_ALLOW`; Safe Browsing is enabled.
- Only same-origin HTTPS resources are loaded inside the WebView. External HTTPS main-frame navigation requires a user gesture and opens outside the WebView. External subresources are blocked.
- TLS certificate errors are cancelled; never call `SslErrorHandler.proceed()`.
- File selection uses `ACTION_OPEN_DOCUMENT` and the Storage Access Framework. Accepted MIME types are parsed as a bounded allowlist; `.json`, `.srt`, `.vtt`, `.txt` and `.ass` are mapped explicitly so a video-plus-transcript import does not force the picker to `video/*` only. The returned user-approved `content://` URIs are passed to WebView and are not copied into app-managed storage.
- Android `Save As` is limited to same-origin approved MP4/SRT/VTT and approved-delivery ZIP endpoints. Query/fragment URLs, external origins, redirects and unrelated routes are rejected. The transfer is streamed with a fixed buffer to the user-selected `content://` destination and a hard 8 GiB cap.
- Session cookies are scoped to the selected HTTPS host by `CookieManager`; engine switching clears the current WebView page and reopens the selected origin. No API key, pairing code, Tailscale auth token or platform credential is stored in preferences.

## Import picker contract

The Studio HTML file input may advertise a mixed list such as `video/*,.json,.srt,.vtt`. `StudioFileTypes` converts those tokens into at most 16 distinct MIME types. With more than one accepted type, Android receives `*/*` plus `Intent.EXTRA_MIME_TYPES`. This preserves the OS-managed picker without broad filesystem permission.

Unit tests cover mixed video/transcript selection, specific single-MIME selection, invalid tokens and empty accept lists. The browser upload protocol remains the existing resumable, bounded TUS/chunk flow; this native file chooser does not claim a successful 15–20 GiB physical-device transfer.

## Alternative private gateway: Cloudflare Tunnel (not configured)

Cloudflare Tunnel uses an outbound-only connection from `cloudflared` to Cloudflare's edge; it avoids opening an inbound port on the laptop. **Tunnel transport is not, by itself, the ClipOps user authorization check.** A future Cloudflare route must be paired with a Cloudflare Access self-hosted application and an explicit allow policy for the approved identity or group before requests reach the Studio. Do not expose the loopback service through a public hostname without that Access gate.

This branch keeps Tailscale Serve as the supported Android laptop path because the existing backend already validates `Tailscale-User-Login` on every request. No Cloudflare account, tunnel, hostname, Access application or DNS record has been configured.

Official references:
- [Cloudflare Tunnel concepts and outbound-only connections](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
- [Cloudflare Access for self-hosted applications](https://developers.cloudflare.com/cloudflare-one/applications/configure-apps/self-hosted-apps/)

## Build and verification

The Android GitHub Actions workflow uses Java 17, Gradle 8.13, Android SDK platform 36 and runs `:app:testDebugUnitTest` plus `:app:assembleDebug`. It checks the Internet/cleartext/manifest permission contract, WebView and endpoint source presence, package ID/version and the APK archive SHA-256 manifest.

The workflow does not boot an Android emulator. A successful build proves compilation, unit tests and packaging only; it does not prove a device can authenticate through Tailscale Serve, select a video-plus-transcript pair, decode a codec, resume an interrupted import or render video.

## Physical-device acceptance checklist

1. Test with an ordinary Android user device signed into the exact backend tailnet owner; verify a different tailnet identity receives HTTP 403, including on initial GET `/`.
2. Test Android WebView TLS verification and external-link handoff with no certificate bypass.
3. Use the system picker to select MP4 plus JSON/SRT/VTT sidecar formats; confirm no camera/storage permission prompt appears.
4. Test upload pause/resume after radio loss, app backgrounding and backend restart; verify no duplicate import or partial project.
5. Download an approved MP4/SRT/VTT/ZIP via Save As; attempt an external URL, redirect and unapproved media route and confirm they are blocked.
6. Test a small authorised file before any larger file. Physical 15–20 GiB end-to-end transfer, full one-hour editorial acceptance, Egyptian Arabic/Franco ASR accuracy and real Samsung codec playback remain not verified.

## Primary developer references

- [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)
- [Tailscale identity and device user headers](https://tailscale.com/docs/concepts/tailscale-identity)
- [Android WebView security guidance](https://developer.android.com/privacy-and-security/security-best-practices#webview)
- [WebViewClient TLS error handling](https://developer.android.com/reference/android/webkit/WebViewClient)
- [WebChromeClient file chooser](https://developer.android.com/reference/android/webkit/WebChromeClient)
- [Storage Access Framework](https://developer.android.com/guide/topics/providers/document-provider)
- [Intent.EXTRA_MIME_TYPES](https://developer.android.com/reference/android/content/Intent#EXTRA_MIME_TYPES)
- [Android command-line and ADB tools](https://developer.android.com/tools/adb)
- [Cloud Shell web preview](https://docs.cloud.google.com/shell/docs/using-web-preview)