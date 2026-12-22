# ClipOps Studio — Round 4 Tools Wiring

This change adds twelve local actions to the existing Tools tab. Each action dispatches to its corresponding Python module; no action is a mock button.

## Actions and boundaries

| UI action | Module work | Result / limitation |
|---|---|---|
| Transcript edit proposal | `clipops_transcript_edit.keep_ranges` | Calculates retained ranges; review-only, does not mutate transcript or render. Word timing can be approximate. |
| Smart reframe | `clipops_reframe.crop_window` + scene detection | Returns a 9:16 crop proposal and scene-change evidence. Focal point is manual; no face detector is bundled and no render is changed. |
| Generate ASS captions | `clipops_caption_styles.build_ass` | Writes downloadable ASS for bold, karaoke, minimal or Arabic RTL styling. |
| Brand kit check | `clipops_brand.check_brand` | Reports safe-area, contrast, font and watermark settings. It does not silently change brand assets. |
| Generate edit proxy | `clipops_proxy.make_proxy` | Writes a speed-first proxy. The module verifies final-export source remains the original. |
| Approval pack | `clipops_approval.build_approval_pack` | Creates a local HTML review page, notes file and same-volume hard link to the rendered preview. No approval or message is sent. |
| Watermark plan | `clipops_watermark.render_plan` | Reports the filter plan only. No existing file is rewritten; final exports stay clean by default. |
| Backup + verify restore | `clipops_archive.archive_project` / `restore_archive` | Writes a ZIP with project metadata and SRT/VTT sidecars, then SHA-256 verifies a restore into a new folder. Source and rendered video are excluded. |
| Save recovery snapshot | `clipops_autosave.Autosaver` | Saves a recovery file now. Successful project edits and review decisions also schedule a debounced 30-second snapshot. Recovery is never auto-applied. |
| Render cache lookup | `clipops_cache.RenderCache.lookup` | Hashes source + selected settings and reports cache hit/miss. It does not change renderer behavior or reuse a file. |
| Check for updates | `clipops_update.check_update` | Fetches/reports branch state only. Never pulls, resets, merges or changes the checked-out branch. |
| Config + logging | `clipops_config.load_config` / `setup_logging` | Loads local non-secret configuration and enables structured local logging. Secret environment values are not returned. |

Tool outputs live below each project's `.clipops-tools/` folder and are served by a project-scoped, path-validated artifact route. ZIP restore rejects absolute/traversal paths and refuses to overwrite existing files. Autosave snapshots omit filesystem and render-output paths.

## Verification

Run focused tests:

```powershell
python -m unittest -v test_enhancements_round4 test_enhancements_round3.ToolDispatch test_enhancements_round3.EndpointWiring
```

Run the real-browser smoke (requires ffmpeg and an installed Playwright Chromium):

```powershell
python tools/test_studio_tools_browser.py
```

The browser smoke uses a one-second synthetic fixture and verifies the 12 added buttons, local API results, artifact downloads and absence of browser page errors. It does not validate commercial footage, macOS startup or Apple VideoToolbox. Those remain gated on Moe running the separate Mac test kit.