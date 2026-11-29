"""Per-caption review records never replace whole-render approval."""
import copy
import unittest

import pilot_caption_review as review


class CaptionReviewTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"start": 1.0, "end": 2.5, "text": "ليه RGB مهم؟", "speaker": "Host",
             "words": [{"start": 1.0, "end": 1.4, "word": "ليه"},
                       {"start": 1.5, "end": 1.8, "word": "RGB"},
                       {"start": 1.9, "end": 2.5, "word": "مهم؟"}]},
            {"start": 3.0, "end": 4.0, "text": "Set your white balance."},
        ]

    def test_each_visible_arabic_and_untrusted_caption_needs_a_named_action(self):
        flags = review.pending(self.rows, [(0, 5)], [], "imported")
        self.assertEqual([item["index"] for item in flags], [0, 1])
        self.assertIn("arabic", flags[0]["reasons"])
        self.assertIn("unverified_import", flags[1]["reasons"])
        first = review.record_review(self.rows, 0, "Editor One", "imported")
        self.assertEqual(first["reviewer"], "Editor One")
        self.assertEqual([item["index"] for item in review.pending(self.rows, [(0, 5)], [first], "imported")], [1])
        second = review.record_review(self.rows, 1, "Editor Two", "imported")
        self.assertEqual(review.pending(self.rows, [(0, 5)], [first, second], "imported"), [])

    def test_only_cues_overlapping_retained_ranges_are_required(self):
        rows = [{"start": 0, "end": 1, "text": "cut"},
                {"start": 1, "end": 2, "text": "partly visible"},
                {"start": 2, "end": 3, "text": "cut too"},
                {"start": 3, "end": 4, "text": "visible"}]
        pending = review.pending(rows, [(1.5, 2), (3, 4)], [], "local ASR")
        self.assertEqual([cue["index"] for cue in pending], [1, 3])
        self.assertTrue(all("unverified_asr" in cue["reasons"] for cue in pending))

    def test_text_times_speaker_and_word_edits_invalidate_only_affected_cue(self):
        records = [review.record_review(self.rows, i, "Editor", "imported") for i in (0, 1)]
        for field in ("text", "start", "end", "speaker", "words"):
            changed = copy.deepcopy(self.rows)
            if field == "text":
                changed[0][field] = "ليه الألوان مهمة؟"
            elif field == "start":
                changed[0][field] = 1.01
            elif field == "end":
                changed[0][field] = 2.6
            elif field == "speaker":
                changed[0][field] = "Guest"
            else:
                changed[0][field][0]["end"] = 1.35
            with self.subTest(field=field):
                self.assertEqual([cue["index"] for cue in review.pending(changed, [(0, 5)], records, "imported")],
                                 [0])

    def test_review_flags_and_forged_client_booleans_do_not_approve(self):
        rows = copy.deepcopy(self.rows)
        rows[0].update(reviewed=True, approved=True, uncertain=True)
        rows[1]["words"] = [{"word": "Set", "confidence": .99}]
        pending = review.pending(rows, [(0, 5)], [{"reviewed": True}, {"approved": True}], "imported")
        self.assertEqual([cue["index"] for cue in pending], [0, 1])
        self.assertTrue(all("uncertain_evidence" in cue["reasons"] for cue in pending))
        record = review.record_review(rows, 0, "Editor", "imported")
        rows[0].pop("uncertain")
        self.assertEqual(review.pending(rows, [(0, 3)], [record], "imported")[0]["index"], 0)
        with self.assertRaisesRegex(ValueError, "named"):
            review.record_review(rows, 0, "   ", "imported")

    def test_identical_cues_at_different_indices_need_separate_reviews(self):
        rows = [{"start": 0, "end": 1, "text": "تجربة"}] * 2
        first = review.record_review(rows, 0, "Editor", "imported")
        self.assertEqual([cue["index"] for cue in review.pending(rows, [(0, 1)], [first], "imported")], [1])

    def test_provenance_changes_invalidate_evidence_and_invalid_ranges_fail_closed(self):
        records = [review.record_review(self.rows, i, "Editor", "imported") for i in (0, 1)]
        self.assertEqual(len(review.pending(self.rows, [(0, 5)], records, "local ASR")), 2)
        self.assertEqual(len(review.pending(self.rows, [(0, 5)], records, None)), 2)
        for ranges in ([], [(0, float("nan"))], [(0, 2), (1, 3)], [(0, 0)]):
            with self.subTest(ranges=ranges), self.assertRaises(ValueError):
                review.pending(self.rows, ranges, records, "imported")


if __name__ == "__main__":
    unittest.main()
