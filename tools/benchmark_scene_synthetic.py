#!/usr/bin/env python3
"""Compare ClipOps scene scans on temporary, locally generated test footage."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

try:
    import resource
except ImportError:  # Windows does not expose process-child CPU time here.
    resource = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import clipops_scene_review as review

SHOTS = [('testsrc2', 4), ('smptebars', 4.5), ('color=c=white', .5),
         ('testsrc2', 4.25), ('color=c=black', 4.5), ('color=c=white', 4.5),
         ('color=c=black', .5), ('testsrc2', 4.5), ('smptebars', 4.75)]
DURATION = sum(duration for _, duration in SHOTS)
TRUTH = [sum(duration for _, duration in SHOTS[:index]) for index in range(1, len(SHOTS))]


def make_fixture(path):
    # Only generated FFmpeg sources are used. The output is created in a new
    # private temporary directory; -n refuses to overwrite even there.
    command = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
               '-filter_complex_threads', '1']
    for kind, duration in SHOTS:
        separator = ':' if '=' in kind else '='
        command += ['-f', 'lavfi', '-i', f'{kind}{separator}size=640x360:rate=24:duration={duration}']
    inputs = ''.join(f'[{index}:v]' for index in range(len(SHOTS)))
    command += ['-filter_complex', f'{inputs}concat=n={len(SHOTS)}:v=1:a=0[out]',
                '-map', '[out]', '-an', '-c:v', 'libx264', '-threads', '2',
                '-preset', 'ultrafast', '-crf', '21', '-pix_fmt', 'yuv420p', '-n', str(path)]
    subprocess.run(command, check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=90)


def candidate_visual(path):
    """Capture the actual candidate visual filter while omitting the audio scan."""
    actual = review._signal_output
    captured = []

    def visual_only(command, timeout):
        if '-vf' in command:
            output = actual(command, timeout)
            captured.append(output)
            return output
        if '-af' in command:
            return ''
        raise RuntimeError('Candidate scan changed; update this comparison before using it')

    with patch.object(review, '_signal_output', side_effect=visual_only):
        review.visual_candidates(path, DURATION, limit=1)
    if len(captured) != 1:
        raise RuntimeError('Expected exactly one candidate visual scan')
    return [float(value) for value in re.findall(
        r'(?m)^frame:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.]+)', captured[0])
        if 0 < float(value) < DURATION]


def match(detected, expected, tolerance=.5):
    # One detection can match at most one known cut, choosing the nearest pair.
    possible = sorted((abs(hit - cut), index, position)
                      for index, hit in enumerate(detected) for position, cut in enumerate(expected)
                      if abs(hit - cut) <= tolerance)
    used_hits, used_cuts, pairs = set(), set(), []
    for _, index, position in possible:
        if index not in used_hits and position not in used_cuts:
            used_hits.add(index)
            used_cuts.add(position)
            pairs.append({'detected': detected[index], 'expected': expected[position],
                          'offset': round(detected[index] - expected[position], 3)})
    return {'matched': len(pairs), 'expected': len(expected), 'detections': len(detected),
            'false_positive': len(detected) - len(pairs), 'false_negative': len(expected) - len(pairs),
            'tolerance_seconds': tolerance, 'pairs': pairs}


def child_cpu():
    if resource is None:
        return None
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def measure(label, function):
    samples, outputs = [], []
    for _ in range(3):
        before_cpu = child_cpu()
        start = time.perf_counter()
        detections = function()
        wall = time.perf_counter() - start
        after_cpu = child_cpu()
        cpu = None if before_cpu is None or after_cpu is None else round(after_cpu - before_cpu, 4)
        samples.append({'wall_seconds': round(wall, 4), 'child_cpu_seconds': cpu})
        outputs.append(detections)
    cpus = [item['child_cpu_seconds'] for item in samples if item['child_cpu_seconds'] is not None]
    return {'method': label, 'detected_times': outputs[0],
            'stable_over_three_runs': all(item == outputs[0] for item in outputs),
            'median_wall_seconds': round(statistics.median(item['wall_seconds'] for item in samples), 4),
            'median_child_cpu_seconds': round(statistics.median(cpus), 4) if cpus else None,
            'samples': samples, 'match': match(outputs[0], TRUTH)}


def benchmark():
    with tempfile.TemporaryDirectory(prefix='clipops-scene-benchmark-') as temporary:
        video = Path(temporary) / 'synthetic.mp4'
        make_fixture(video)
        results = [measure('candidate_visual_only', lambda: candidate_visual(video)),
                   measure('scene_review_threshold_0.30', lambda: review.scene_review(video, 0, DURATION)['scene_boundaries']),
                   measure('scene_review_threshold_0.22', lambda: review.scene_review(video, 0, DURATION, threshold=.22)['scene_boundaries'])]
        version = subprocess.check_output(['ffmpeg', '-version'], text=True, timeout=10).splitlines()[0]
        return {'fixture': {'duration_seconds': DURATION, 'dimensions': [640, 360], 'fps': 24,
                            'source': 'generated color/test patterns', 'ground_truth_seconds': TRUTH},
                'source_sha256': hashlib.sha256(Path(review.__file__).read_bytes()).hexdigest(),
                'environment': {'platform': platform.platform(), 'python': platform.python_version(),
                                'ffmpeg': version, 'child_cpu_available': resource is not None},
                'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='write JSON to a new file; never overwrite an existing file')
    args = parser.parse_args()
    data = json.dumps(benchmark(), indent=2) + '\n'
    if args.output:
        try:
            with args.output.open('x', encoding='utf-8') as target:
                target.write(data)
        except FileExistsError:
            parser.error('output already exists; choose a new file')
    print(data, end='')


if __name__ == '__main__':
    main()
