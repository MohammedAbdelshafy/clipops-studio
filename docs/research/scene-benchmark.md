# Synthetic scene-scan comparison

The comparison exercises two existing ClipOps FFmpeg paths on a generated 32-second, 640×360/24 fps sequence of nine test-pattern, bar, black and white shots. Eight known hard cuts occur at 4, 8.5, 9, 13.25, 17.75, 22.25, 22.75 and 27.25 seconds; two shots last 0.5 seconds. Each detection is matched once, to the nearest unmatched cut within 0.5 seconds. There is no real footage, audio, model or third-party detector in this comparison.

The initial run on 2026-11-30 used `clipops_scene_review.py` from commit `e7ffb9b3b33cb994fc45efa5a4d571580eeda067`, SHA-256 `462b0ef93790e18661fc083e33028ae4f998d324538ffc29a5b9af9e207f93ee`. It ran in a Linux x86-64 KVM container on an AMD EPYC 9V74 host, with three CPUs visible, a two-CPU cgroup quota and an 8 GiB memory limit. Python was 3.12.14 and FFmpeg was 7.1.5-0+deb13u1. Values below are medians of three runs; child CPU is user plus system time spent by subprocesses.

| Scan | Matched cuts | False detections | Median wall time | Median child CPU |
|---|---:|---:|---:|---:|
| Candidate visual scan: 1 fps, 160 px, threshold 0.22 | 7 / 8 | 0 | 0.2151 s | 0.2613 s |
| Scene review: 4 fps, 320 px, threshold 0.30 | 8 / 8 | 0 | 0.1963 s | 0.3239 s |
| Scene review control: 4 fps, 320 px, threshold 0.22 | 8 / 8 | 0 | 0.1851 s | 0.3102 s |

The first scan missed the start of the 0.5-second shot at 8.5 seconds; its detections were `[4, 9, 13, 18, 22, 23, 27]`. Both review scans returned `[4, 8.5, 9, 13.25, 17.75, 22.25, 22.75, 27.25]`. Results were stable across the three runs. The review scan used about 24% more child CPU in this small initial run; elapsed times were short and noisy. Different sampling rates, scales, thresholds and FFmpeg thread settings prevent attributing the difference to one variable.

To reproduce from the repository root with Python 3 and a local FFmpeg build with `libx264`:

```bash
python tools/benchmark_scene_synthetic.py
```

The script generates footage in a unique temporary directory and deletes it on completion. It measures the actual candidate visual filter while suppressing its audio scan, then measures `scene_review` at both thresholds. Candidate ranking overhead is included but not evaluated. JSON on standard output records the source-file SHA-256, detected times, matching evidence, individual samples and environment. To retain it, pass `--output /path/to/new-results.json`; an existing file is refused. On systems without Python's `resource` module, including Windows, child CPU fields are `null`. No network access or additional package is required by the benchmark.

A second run of the portable script against the same source-file hash in this Linux environment matched 7/8, 8/8 and 8/8, respectively, with no false detections. Its median wall times were 0.2155, 0.1634 and 0.1786 seconds. A separate check confirmed that an existing output file was preserved, and the missing-`resource` fallback returned `null` CPU measurements; neither is a Windows execution test.

These high-contrast cuts align with the 4 fps sample grid. The benchmark says nothing about fades, similar-looking shots, motion, faces, speech, story quality or runtime on the HP ENVY, Windows or WSL2. Treat the results as a reason to keep scene hints advisory and test representative rights-cleared footage on the target machine, not as proof of production accuracy.
