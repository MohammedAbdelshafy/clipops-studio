"""A stale timeline cannot silently overwrite a newer saved edit."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pilot


class TimelineConcurrencyTests(unittest.TestCase):
    def test_timing_compare_and_save_is_inside_project_lock(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            source, transcript, root = base / 'source.mp4', base / 'transcript.json', base / 'projects'
            source.write_bytes(b'synthetic source placeholder')
            transcript.write_text(json.dumps({'segments': [{'start': 0, 'end': 10, 'text': 'A full thought.'}]}))
            item = {'start': 0, 'end': 10, 'title': 'Fixture', 'description': '', 'cta': '', 'score': 50}
            with patch.object(pilot.pilot_qc, 'validate_source', return_value={
                    'duration': 12., 'dimensions': [1920, 1080], 'has_audio': True}), \
                 patch.object(pilot.pilot_intelligence, 'rank_candidates', return_value=[item]):
                job = pilot.create_project(source, root, transcript=transcript, rights=True)
                pilot.process_project(root, job, render_count=0)
            before = {'start': 0, 'end': 10, 'remove_ranges': [], 'punch_ins': []}
            pilot.edit_project(root, job, candidate_id='c01', start=1, expected_timing=before)
            with self.assertRaisesRegex(ValueError, 'changed elsewhere'):
                pilot.edit_project(root, job, candidate_id='c01', start=2, expected_timing=before)
            current = pilot.get_project(root, job)['candidates'][0]
            self.assertEqual(current['start'], 1)
            self.assertEqual(current['end'], 10)
            with self.assertRaisesRegex(ValueError, 'Invalid expected'):
                pilot.edit_project(root, job, candidate_id='c01', start=2, expected_timing={'start': 1})
            self.assertEqual(pilot.get_project(root, job)['candidates'][0]['start'], 1)


if __name__ == '__main__':
    unittest.main()
