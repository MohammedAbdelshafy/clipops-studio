"""Non-destructive, on-demand local visual transition hints using installed FFmpeg.

A histogram-based scene score is not semantic video understanding. Never apply
scene cuts automatically: a hard camera cut can be the correct editorial choice.
"""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path
import re
import subprocess
import threading

import pilot_qc

SHOWINFO = re.compile(r'\[Parsed_showinfo_\d+[^\]]*\].*?pts_time:\s*([0-9]+(?:\.[0-9]+)?)')


def _signal_output(command, timeout):
    """Bound both output and wall time while draining FFmpeg pipes on Windows too."""
    try:
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        raise RuntimeError('Local FFmpeg is required for visual-only analysis') from exc
    buffers = [bytearray(), bytearray()]
    errors = []

    def drain(stream, index, maximum):
        try:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    return
                if len(buffers[index]) + len(chunk) > maximum:
                    errors.append('Visual analysis exceeded its diagnostic output limit')
                    proc.kill()
                    return
                buffers[index].extend(chunk)
        except OSError:
            errors.append('Unable to read local analysis output')
            if proc.poll() is None:
                proc.kill()

    readers = [threading.Thread(target=drain, args=(proc.stdout, 0, 4 * 1024**2), daemon=True),
               threading.Thread(target=drain, args=(proc.stderr, 1, 128 * 1024), daemon=True)]
    for thread in readers:
        thread.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        proc.wait()
        raise RuntimeError('Local visual analysis exceeded its time limit') from exc
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        for thread in readers:
            thread.join()
        proc.stdout.close()
        proc.stderr.close()
    if errors:
        raise RuntimeError(errors[0])
    if proc.returncode:
        raise ValueError('Unable to analyze visual or audio signals in this local source')
    return buffers[0].decode('utf-8', 'replace')


def _window_candidates(duration, scenes, pauses, limit, min_seconds, max_seconds):
    """Rank pause-bounded windows; a score is not evidence of semantic quality."""
    anchors = {0.0, duration}
    for start, end in pauses:
        # The midpoint is a quiet cut for a short pause. For a long silent run,
        # expose both edges rather than force silence into both neighbors.
        anchors.update(((start + end) / 2,) if end - start <= 3 else (start, end))
    anchors = sorted(anchors)
    scenes = sorted(scenes)
    starts = [start for start, _ in pauses]
    silent_prefix = [0.0]
    for start, end in pauses:
        silent_prefix.append(silent_prefix[-1] + end - start)

    def silence_before(t):
        index = bisect_left(starts, t)
        total = silent_prefix[index]
        if index and pauses[index - 1][1] > t:
            total -= pauses[index - 1][1] - t
        return total

    target = min(max_seconds, max(min_seconds, 29.0))
    pool = []
    for index, start in enumerate(anchors):
        best = None
        for later in range(index + 1, len(anchors)):
            end = anchors[later]
            span = end - start
            if span > max_seconds:
                break
            if span < min_seconds:
                continue
            silent = silence_before(end) - silence_before(start)
            if silent / span > .50:
                continue
            changes = bisect_left(scenes, end) - bisect_right(scenes, start)
            components = {'sampled_scene_changes': min(30, changes * 6),
                          'duration_fit': round(20 * max(0.0, 1 - abs(span - target) / target)),
                          'non_silent_fraction': round(20 * (1 - silent / span))}
            score = sum(components.values())
            item = {'start': round(start, 3), 'end': round(end, 3), 'score': score,
                    'score_type': 'visual_audio_heuristic', 'score_components': components,
                    'title': f'Possible moment at {int(start // 60):02d}:{int(start % 60):02d}',
                    'description': '', 'cta': '', 'preview': '', 'topics': [],
                    'signals': (['audio_pause'] if silent > 0 else []) + (['sampled_scene_change'] if changes else []),
                    'rationale': [f'{changes} sampled visual changes occur within this window.',
                                  'Boundaries use detected quiet pauses or the source edge.',
                                  'No speech meaning, hook, completeness, or captions were analyzed. Review source and timing.']}
            if best is None or (score, -span) > (best['score'], -(best['end'] - best['start'])):
                best = item
        if best:
            pool.append(best)

    chosen, used = [], Counter()
    bin_width = max(max_seconds, duration / min(8, limit))
    while pool and len(chosen) < limit:
        def chapter(item):
            return int(item['start'] / bin_width)
        index = max(range(len(pool)), key=lambda i: (pool[i]['score'] - 4 * used[chapter(pool[i])], -pool[i]['start']))
        item = pool.pop(index)
        chosen.append(item)
        used[chapter(item)] += 1
        pool = [other for other in pool if min(item['end'], other['end']) - max(item['start'], other['start'])
                <= .15 * min(item['end'] - item['start'], other['end'] - other['start'])]
    return sorted(chosen, key=lambda item: (-item['score'], item['start']))


def visual_candidates(source, duration, *, limit=24, min_seconds=12, max_seconds=55):
    """Return local, advisory pause/scene suggestions without inventing a transcript.

    The scene detector samples one frame per second and silence is only a quiet
    audio signal, not proof of a sentence boundary. Named editorial review remains
    necessary, even when a quiet pause is detected.
    """
    if (isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration)
            or not 0 < duration <= pilot_qc.MAX_SOURCE_SECONDS):
        raise ValueError('Invalid source duration for visual analysis')
    if (type(limit) is not int or not 1 <= limit <= 30
            or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                   for value in (min_seconds, max_seconds))
            or not 0 < min_seconds <= max_seconds <= 180):
        raise ValueError('Invalid visual candidate count or time range')
    path = Path(source)
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in {'.mp4', '.mov', '.mkv', '.webm'}:
        raise ValueError('Select an available local video source')
    timeout = max(60, min(7200, int(duration * 2) + 30))
    base = ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-xerror',
            '-max_alloc', '268435456', *pilot_qc.MEDIA_INPUT_OPTIONS, '-i', str(path)]
    visual = _signal_output([*base, '-map', '0:V:0', '-an', '-sn', '-dn', '-filter_threads', '1',
        '-vf', "fps=1,scale=160:-2,select='gt(scene,0.22)',metadata=mode=print:file=-",
        '-f', 'null', '-'], timeout)
    audio = _signal_output([*base, '-map', '0:a:0', '-vn', '-sn', '-dn', '-filter_threads', '1',
        '-af', 'silencedetect=noise=-35dB:d=0.45,ametadata=mode=print:file=-',
        '-f', 'null', '-'], timeout)
    scenes = [float(value) for value in re.findall(r'(?m)^frame:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.]+)', visual)]
    scenes = [value for value in scenes if 0 < value < duration]
    pauses, start = [], None
    for kind, raw in re.findall(r'(?m)^lavfi\.silence_(start|end)=(-?[\d.]+)', audio):
        point = min(duration, max(0.0, float(raw)))
        if kind == 'start':
            start = point
        elif start is not None:
            if point > start:
                pauses.append((start, point))
            start = None
    if start is not None and duration > start:
        pauses.append((start, duration))
    return _window_candidates(float(duration), scenes, pauses, limit, min_seconds, max_seconds)


def scene_review(source, start, end, *, threshold=0.30):
    if isinstance(start, bool) or isinstance(end, bool):
        raise ValueError('Invalid scene review time interval')
    try:
        start, end = float(start), float(end)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Invalid scene review time interval') from exc
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or not .25 <= end - start <= 180:
        raise ValueError('Scene reviews must cover at most 180 seconds of real media')
    if not isinstance(threshold, (float, int)) or isinstance(threshold, bool) or not .18 <= threshold <= .65:
        raise ValueError('Invalid visual change threshold')
    path = Path(source)
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in {'.mp4', '.mov', '.mkv', '.webm'}:
        raise ValueError('Select an available local video source')
    # Only local input. Frame resizing occurs after local media decode; capped
    # scan time and frame rate keep this an explicit per-clip review operation.
    filtergraph = f"setpts=PTS-STARTPTS,fps=4,scale=320:-2,select='gt(scene,{float(threshold):.3f})',showinfo"
    command = ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'info',
               '-protocol_whitelist', 'file', '-ss', f'{start:.3f}', '-i', str(path),
               '-t', f'{end-start:.3f}', '-an', '-vf', filtergraph,
               '-fps_mode', 'vfr', '-f', 'null', '-']
    try:
        run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=45, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('Local scene analysis unavailable or exceeded the 45-second limit') from exc
    if run.returncode != 0:
        raise ValueError('Unable to inspect visual changes in the local media')
    local = []
    for match in SHOWINFO.finditer(run.stderr.decode('utf-8', 'replace')):
        moment = float(match[1])
        if .10 < moment < end-start-.10 and (not local or moment - local[-1] > .35):
            local.append(moment)
        if len(local) >= 64:
            break
    # Source-relative timestamps are calculated from the requested trim start.
    return {'source_range': [start, end], 'scene_boundaries': [round(start + t, 3) for t in local],
            'method': 'local_ffmpeg_frame_change', 'threshold': round(float(threshold), 3),
            'sample_rate_fps': 4, 'advisory_only': True,
            'warning': 'Visual changes are sampled frame differences, not safe automatic clip boundaries. Review every cut and speaker switch.'}
