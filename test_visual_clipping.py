"""Regression and local-media coverage for opt-in captionless visual suggestions."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile

import clipops_scene_review as scene
import pilot
import pilot_qc
import studio
import studio_delivery


class VisualWindowsTests(unittest.TestCase):
    def test_windows_use_observed_pauses_and_suppress_overlap(self):
        pauses = [(9, 10), (19, 20), (29, 30)]
        picks = scene._window_candidates(40, [10, 20, 30], pauses, 24, 12, 55)
        self.assertTrue(picks)
        anchors = {0, 9.5, 19.5, 29.5, 40}
        for pick in picks:
            self.assertIn(pick['start'], anchors)
            self.assertIn(pick['end'], anchors)
            self.assertEqual(pick['score_type'], 'visual_audio_heuristic')
            self.assertIn('No speech meaning', pick['rationale'][-1])
            self.assertFalse(pick['description'])
            self.assertFalse(pick['cta'])
        for index, first in enumerate(picks):
            for second in picks[index + 1:]:
                overlap = min(first['end'], second['end']) - max(first['start'], second['start'])
                self.assertLessEqual(overlap, .15 * min(first['end'] - first['start'], second['end'] - second['start']))

    def test_no_arbitrary_long_cuts_or_all_silence(self):
        self.assertEqual(scene._window_candidates(120, [20, 40, 60], [], 24, 12, 55), [])
        self.assertEqual(scene._window_candidates(30, [], [(0, 30)], 24, 12, 55), [])
        with self.assertRaises(ValueError):
            scene.visual_candidates('/missing.mp4', float('nan'))
        with self.assertRaises(ValueError):
            scene.visual_candidates('/missing.mp4', 10, min_seconds='invalid')

    def test_studio_mode_is_explicit_and_does_not_use_configured_model(self):
        handler = object.__new__(studio.DeskHandler)
        engine = Mock()
        handler.server = SimpleNamespace(model=Path('/configured/model'), engine=engine, root=Path('/private'))
        metadata = {'rights': True, 'filename': 'sample.mp4', 'mime': 'video/mp4',
                    'transcript': None, 'visual_only': True}
        spec = handler._import_metadata(metadata)
        with TemporaryDirectory() as temp:
            handler._create_job(Path(temp) / 'sample.mp4', Path(temp), spec)
        self.assertTrue(engine.create_project.call_args.kwargs['visual_only'])
        self.assertIsNone(engine.create_project.call_args.kwargs['model'])
        with self.assertRaises(studio.RequestError):
            handler._import_metadata({**metadata, 'transcript': {'segments': []}})
        with self.assertRaises(studio.RequestError):
            handler._import_metadata({**metadata, 'visual_only': 'true'})


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Local FFmpeg/FFprobe required')
class VisualMediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.work = Path(cls.temp.name)
        cls.source = cls.work / 'synthetic.mp4'
        command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
                   '-f', 'lavfi', '-i', 'testsrc2=s=180x320:r=12:d=14',
                   '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=14',
                   '-af', "volume=volume=0:enable='between(t,6,7)'",
                   '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', str(cls.source)]
        subprocess.run(command, check=True, capture_output=True, timeout=60)

    def test_actual_scene_changes_and_audio_pauses_are_sampled(self):
        source = self.work / 'scenes.mp4'
        command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
                   '-f', 'lavfi', '-i', 'color=c=red:s=160x90:r=10:d=8',
                   '-f', 'lavfi', '-i', 'color=c=blue:s=160x90:r=10:d=8',
                   '-f', 'lavfi', '-i', 'color=c=green:s=160x90:r=10:d=8',
                   '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=16000:duration=24',
                   '-filter_complex', "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v];"
                                      "[3:a]volume=volume=0:enable='between(t,7,8)+between(t,15,16)'[a]",
                   '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                   '-c:a', 'aac', '-shortest', str(source)]
        subprocess.run(command, check=True, capture_output=True, timeout=60)
        candidates = scene.visual_candidates(source, 24)
        self.assertTrue(candidates)
        self.assertGreaterEqual(candidates[0]['score_components']['sampled_scene_changes'], 12)
        self.assertTrue(all(p['start'] in (0, 24) or abs(p['start'] - 7.5) < .1
                            or abs(p['start'] - 15.5) < .1 for p in candidates))

    def test_visual_project_can_add_a_local_asr_transcript(self):
        root = self.work / 'asr-projects'
        job = pilot.create_project(self.source, root, rights=True, reference=True,
                                   visual_only=True, resolution=720, render_count=0)
        before = pilot.process_project(root, job, render_count=0)
        model = self.work / 'local-model'
        model.mkdir()
        rows = [{'start': 0, 'end': 3, 'text': 'A test transcript.'}]
        with patch('pilot_intelligence.transcribe_local', return_value={'segments': rows, 'language': 'en'}):
            after = pilot.process_project(root, job, render_count=0, model=model)
        self.assertFalse(after['visual_only'])
        self.assertEqual(after['transcription']['method'], 'local ASR')
        self.assertEqual(after['segments'], rows)
        self.assertEqual([c['id'] for c in before['candidates']], [c['id'] for c in after['candidates']])

    def test_real_local_import_render_qc_and_named_approval(self):
        root = self.work / 'projects'
        with self.assertRaisesRegex(ValueError, 'transcript or a local speech model'):
            pilot.create_project(self.source, root, rights=True, reference=True)
        job = pilot.create_project(self.source, root, rights=True, reference=True,
                                   visual_only=True, resolution=720, render_count=0)
        state = pilot.process_project(root, job, render_count=0)
        self.assertTrue(state['visual_only'])
        self.assertEqual(state['segments'], [])
        self.assertEqual(len(state['candidates']), 1)
        clip_id = state['candidates'][0]['id']
        with self.assertRaises(ValueError):
            pilot.get_media_path(root, job, clip_id, 'export')
        pilot.edit_project(root, job, encoder='cpu')
        state = pilot.process_project(root, job, clip_ids=[clip_id])
        clip = state['candidates'][0]
        self.assertTrue(clip['rendered'], clip.get('render_error'))
        self.assertEqual(clip['render']['encoder_requested'], 'cpu')
        self.assertTrue(clip['render']['encoder_probes'])
        self.assertTrue(clip['qc']['passed'], clip['qc'])
        self.assertTrue(clip['qc']['checks']['caption_intentionally_disabled'])
        self.assertEqual(clip['qc']['evidence']['captions']['count'], 0)
        self.assertEqual(clip['review'], 'pending')
        with self.assertRaises(ValueError):
            pilot.review_clip(root, job, clip_id, 'approved', 'Test reviewer', False)
        pilot.review_clip(root, job, clip_id, 'approved', 'Test reviewer', True)
        output = pilot.get_media_path(root, job, clip_id, 'export')
        archive = self.work / 'captionless-delivery.zip'
        studio_delivery.bundle_approved(pilot, root, job, archive)
        with zipfile.ZipFile(archive) as bundle:
            self.assertEqual(bundle.read(f'{clip_id}/clip.srt').strip(), b'')
            self.assertTrue(bundle.read(f'{clip_id}/clip.vtt').startswith(b'WEBVTT'))
        missing = pilot_qc.inspect_export(output, 14, [720, 1280], [], require_sidecars=True)
        self.assertFalse(missing['passed'])
        self.assertFalse(missing['checks']['caption_timing'])
        bad = pilot_qc.inspect_export(output, 14, [720, 1280],
                                      [{'start': 4, 'end': 2, 'text': 'invalid'}], allow_no_captions=True)
        self.assertFalse(bad['passed'])
        self.assertFalse(bad['checks']['caption_timing'])
        changed = pilot.edit_project(root, job, segments=[{'start': 0, 'end': 3, 'text': 'Edited test caption.'}])
        self.assertFalse(changed['visual_only'])
        self.assertFalse(changed['candidates'][0]['rendered'])
        self.assertEqual(changed['candidates'][0]['review'], 'pending')


if __name__ == '__main__':
    unittest.main()
