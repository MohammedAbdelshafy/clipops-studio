---
name: clipops-hardware-delivery
description: Verify local hardware rendering, export quality, media rights and dependency obligations before ClipOps delivery.
---
# ClipOps hardware and delivery review

1. Record the operating system, CPU, RAM, FFmpeg build, GPU and driver. Start from CPU encoding; enable QSV or NVENC only after a real test encode and decode on the target machine, with a working CPU fallback.
2. Process originals locally; use proxies for preview and keep original source identity for final renders. Limit concurrent jobs and record memory, elapsed time and recovery behavior on representative inputs.
3. Probe streams and durations with `ffprobe`; decode and inspect actual beginning, middle and end frames, listen for edits and sync, and review captions in their safe area. The existing `pilot_qc.py` is a technical gate, not a substitute for editorial approval.
4. Verify source, reference, music, font and logo rights for the intended use. Check exact dependency versions, build flags and licenses, including FFmpeg's linked libraries; treat unfamiliar or custom terms as requiring review.
5. Capture the exact build, settings and reviewer outcome. Keep desktop update preparation reversible, preserve user edits and verify the target commit and checks before any separate installation step.
