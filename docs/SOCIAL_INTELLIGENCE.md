# ClipOps Daily Social Intelligence

## Purpose

Produce a daily evidence-led report for the ClipOps short-form clipping workflow. Keep first-party account analytics separate from public platform/product intelligence and editorial hypotheses.

The desktop pipeline in clipops_social_intel.py is read-only. It imports official CSV/JSON exports into a private local inbox, optionally checks public YouTube channel RSS feeds, writes JSON/Markdown/HTML reports and never schedules or publishes content.

## Supported sources

- Official user-exported CSV/JSON analytics from TikTok, YouTube, Instagram, Facebook, Bluesky, X and LinkedIn.
- Metricool post/video exports; known TikTok, YouTube and Bluesky field prefixes are normalized.
- Public YouTube RSS for new-upload discovery only. RSS is not a performance API and provides no view, retention or reach analytics.

Metric names and definitions vary by platform. The report compares only the same platform/account. Missing views, saves, watch time or engagement counts remain unknown rather than becoming zero. Posts without view counts can still be retained for text-first networks, while view-derived rates stay unavailable. Small samples are marked and do not produce outlier recommendations before five comparable posts exist.

## Import folder

Place official CSV/JSON exports in:

```text
<ClipOps-private-root>/.clipops-social-intel/inbox/
```

Default private data roots:

- Windows: %USERPROFILE%\ClipOps-private
- macOS: ~/ClipOps-private

Default report folder:

```text
<ClipOps-private-root>/.clipops-social-intel/reports/
```

The Studio tool also creates a project-linked review copy under that project's private tools folder.

Limits: 50 input files, 10 MB per file and 50,000 source rows per run. Symlinked roots and report paths outside the private root are rejected. The inbox and reports must remain private and must not be committed to Git.

## Daily scheduling

Windows (current user, 08:00 local time):

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install-social-intel-schedule-windows.ps1
```

macOS (current user, 08:00 local time):

```bash
bash tools/install-social-intel-schedule-macos.sh
```

Both schedule a local, read-only report. A scheduled task does not itself connect account APIs or download platform analytics; updated official/Metricool exports must be placed in the inbox. Public YouTube RSS is optional and requires a user-created watchlist.json.

## Recommendations and operating policy

The daily report summarizes median views and engagement/share/save rates per account, post-level leaders, known snapshot deltas and suggested creative tests. Completion rate and average-watch ratio are reported separately and never share a baseline. It does not create a cross-platform winner score or claim secret knowledge of ranking algorithms.

- Respect platform terms and official export permissions. Do not scrape private/gated endpoints.
- Do not collect personal data from viewer accounts or comments.
- No DMs, email, campaign joins, account changes, scheduling, publishing or paid promotion.
- No user credentials or session cookies are stored by this feature.