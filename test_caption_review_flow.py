"""Individual caption reviews must gate real project approval and delivery."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pilot
import pilot_caption_review as review
from studio import project_view


class CaptionReviewFlowTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / 'projects'
        self.source = self.work / 'source.mp4'
        self.source.write_bytes(b'local source fixture')
        self.transcript = self.work / 'transcript.json'
        self.transcript.write_text(json.dumps({'segments': [
            {'start': 0, 'end': 3, 'text': 'إزاي تختار الألوان الصح؟'},
            {'start': 4, 'end': 7, 'text': 'A second complete idea.'},
            {'start': 8, 'end': 11, 'text': 'A final thought.'},
        ]}, ensure_ascii=False), encoding='utf-8')
        self.patches = [
            patch.object(pilot.pilot_qc, 'validate_source', return_value={
                'duration': 12., 'dimensions': [1920, 1080], 'has_audio': True}),
            patch.object(pilot.pilot_intelligence, 'rank_candidates', return_value=[
                {'start': 0, 'end': 11, 'title': 'Fixture', 'description': '', 'cta': '', 'score': 50}]),
            patch.object(pilot.pilot_qc, 'inspect_export', return_value={
                'passed': True, 'checks': {'full_decode': True}, 'evidence': {}}),
            patch.object(pilot.pilot_edit, 'render', side_effect=self.render),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        self.job = pilot.create_project(self.source, self.root, transcript=self.transcript, rights=True)
        pilot.process_project(self.root, self.job, render_count=1)

    def render(self, source, target, start, end, rows, *args, **kwargs):
        target.write_bytes(b'rendered clip')
        target.with_suffix('.srt').write_text('fixture', encoding='utf-8')
        target.with_suffix('.vtt').write_text('WEBVTT\n', encoding='utf-8')
        return {'dimensions': [1080, 1920], 'captions': []}

    def pending(self):
        return project_view(pilot.get_project(self.root, self.job), True)['caption_review_pending']

    def approve_cue(self, item, reviewer='Editor'):
        pilot.review_caption(self.root, self.job, item['index'], item['cue_key'], reviewer)

    def test_each_retained_cue_needs_named_review_and_edits_invalidate_it(self):
        cues = self.pending()
        self.assertEqual([item['index'] for item in cues], [0, 1, 2])
        self.assertIn('arabic', cues[0]['reasons'])
        with self.assertRaisesRegex(ValueError, '[Cc]aption'):
            pilot.review_clip(self.root, self.job, 'c01', 'approved', 'Editor', True)
        with self.assertRaisesRegex(ValueError, '[Cc]aption|changed'):
            pilot.review_caption(self.root, self.job, 0, '0' * 64, 'Editor')
        self.approve_cue(cues[0])
        self.assertEqual([item['index'] for item in self.pending()], [1, 2])
        with self.assertRaisesRegex(ValueError, '[Cc]aption'):
            pilot.review_clip(self.root, self.job, 'c01', 'approved', 'Editor', True)
        for item in self.pending():
            self.approve_cue(item)
        self.assertEqual(self.pending(), [])
        # Individual cue evidence is not a substitute for the clip/rights gate.
        with self.assertRaisesRegex(ValueError, 'rights'):
            pilot.review_clip(self.root, self.job, 'c01', 'approved', 'Editor', False)
        pilot.review_clip(self.root, self.job, 'c01', 'approved', 'Editor', True)
        self.assertTrue(pilot.get_media_path(self.root, self.job, 'c01', 'export').is_file())
        rows = pilot.get_project(self.root, self.job)['segments']
        rows[0]['text'] = 'إزاي تختار اللون الصح؟'
        pilot.edit_project(self.root, self.job, segments=rows)
        self.assertEqual([item['index'] for item in self.pending()], [0])
        with self.assertRaisesRegex(ValueError, '[Cc]aption|changed'):
            pilot.review_caption(self.root, self.job, 0, cues[0]['cue_key'], 'Editor')
        with self.assertRaises(ValueError):
            pilot.get_media_path(self.root, self.job, 'c01', 'export')

    def test_old_approval_cannot_bypass_review_and_removed_cues_are_excluded(self):
        for item in self.pending():
            self.approve_cue(item)
        pilot.review_clip(self.root, self.job, 'c01', 'approved', 'Editor', True)
        directory = pilot.project_dir(self.root, self.job)
        state = pilot.load_json(directory / pilot.PROJECT_FILE)
        # Model a project approved by an older build that had no cue evidence.
        state.pop('caption_reviews')
        pilot.save_state(directory, state)
        with self.assertRaisesRegex(ValueError, '[Cc]aption'):
            pilot.get_media_path(self.root, self.job, 'c01', 'export')
        self.assertTrue(pilot.get_media_path(self.root, self.job, 'c01', 'preview').is_file())
        pilot.edit_project(self.root, self.job, candidate_id='c01', remove_ranges=[[4, 7]])
        pilot.process_project(self.root, self.job, render_count=1, clip_ids=['c01'])
        for item in self.pending():
            if item['index'] != 1:
                self.approve_cue(item)
        self.assertEqual([item['index'] for item in self.pending()], [1])
        pilot.review_clip(self.root, self.job, 'c01', 'approved', 'Editor', True)
        self.assertTrue(pilot.get_media_path(self.root, self.job, 'c01', 'export').is_file())


if __name__ == '__main__':
    unittest.main()
