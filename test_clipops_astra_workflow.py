import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import clipops_astra_workflow as astra


class TestAstraClipOpsWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.project = self.base / "project"
        self.project.mkdir()
        self.output = self.base / "report"
        self.project_id = "a" * 32
        self.transcript_name = "transcript-" + "b" * 32 + ".json"
        cues = []
        for index in range(12):
            start = index * 3.0
            cues.append({
                "start": start, "end": start + 2.4,
                "text": f"The key lesson number {index} is to test every claim before you publish it.",
                "speaker": "Host",
            })
        (self.project / self.transcript_name).write_text(json.dumps(cues), encoding="utf-8")
        state = {
            "id": self.project_id, "name": "Synthetic test project",
            "source": {"duration": 40.0},
            "transcript_file": self.transcript_name,
            "candidates": [{"id": "c01", "start": 0.0, "end": 30.0, "score": 72.5}],
        }
        (self.project / "project.json").write_text(json.dumps(state), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_review_is_offline_and_non_destructive(self):
        before = {p.name: p.read_bytes() for p in self.project.iterdir()}
        report = astra.build_review(self.project)
        after = {p.name: p.read_bytes() for p in self.project.iterdir()}
        self.assertEqual(before, after)
        self.assertEqual(report["decision"], "HUMAN_REVIEW_REQUIRED")
        self.assertGreaterEqual(report["candidate_count"], 1)
        self.assertFalse(report["guardrails"]["network_calls"])
        self.assertFalse(report["guardrails"]["model_calls"])
        self.assertFalse(report["guardrails"]["rendered"])
        self.assertFalse(report["guardrails"]["approval_granted"])
        self.assertTrue(all(c["requires_human_review"] for c in report["candidates"]))
        self.assertTrue(all(c["clip_approved"] is False for c in report["candidates"]))
        self.assertTrue(all(c["unverified_check_count"] == 3 for c in report["candidates"]))

    def test_heuristic_proposals_are_added_and_labeled(self):
        state = json.loads((self.project / "project.json").read_text())
        state["candidates"] = []
        (self.project / "project.json").write_text(json.dumps(state))
        report = astra.build_review(self.project, generated_count=3)
        origins = {c["origin"] for c in report["candidates"]}
        self.assertIn("offline_window_heuristic", origins)
        self.assertTrue(all(c["source_range"][1] <= 40.0 for c in report["candidates"]))

    def test_generated_proposal_count_can_be_zero(self):
        report = astra.build_review(self.project, generated_count=0)
        self.assertEqual(report["candidate_count"], 1)

    def test_missing_timed_transcript_fails_closed(self):
        state = json.loads((self.project / "project.json").read_text())
        state["transcript_file"] = None
        (self.project / "project.json").write_text(json.dumps(state))
        with self.assertRaisesRegex(astra.AstraClipOpsError, "timed transcript"):
            astra.build_review(self.project)

    def test_transcript_cue_beyond_source_duration_fails(self):
        cues = [{"start": 39.0, "end": 41.0, "text": "This cue is outside the actual source duration."}]
        (self.project / self.transcript_name).write_text(json.dumps(cues))
        with self.assertRaisesRegex(astra.AstraClipOpsError, "extends beyond"):
            astra.build_review(self.project)

    def test_non_object_project_state_fails_closed(self):
        (self.project / "project.json").write_text("[]")
        with self.assertRaisesRegex(astra.AstraClipOpsError, "JSON object"):
            astra.build_review(self.project)

    def test_extreme_integer_candidate_is_excluded(self):
        state = json.loads((self.project / "project.json").read_text())
        state["candidates"].append({"id": "oversized", "start": 10**1000, "end": 10**1001})
        (self.project / "project.json").write_text(json.dumps(state))
        report = astra.build_review(self.project, generated_count=0)
        self.assertIn("oversized", report["invalid_existing_candidate_ids"])

    def test_candidate_outside_source_is_excluded(self):
        state = json.loads((self.project / "project.json").read_text())
        state["candidates"].append({"id": "bad", "start": 0.0, "end": 50.0, "score": 99})
        (self.project / "project.json").write_text(json.dumps(state))
        report = astra.build_review(self.project, generated_count=0)
        self.assertEqual(report["invalid_existing_candidate_ids"], ["bad"])
        self.assertEqual(report["candidate_count"], 1)

    def test_project_symlink_transcript_rejected(self):
        target = self.base / "outside.json"
        target.write_text("[]", encoding="utf-8")
        transcript = self.project / self.transcript_name
        transcript.unlink()
        transcript.symlink_to(target)
        with self.assertRaisesRegex(astra.AstraClipOpsError, "linked"):
            astra.build_review(self.project)

    def test_project_root_symlink_rejected(self):
        linked = self.base / "linked-project"
        linked.symlink_to(self.project, target_is_directory=True)
        with self.assertRaisesRegex(astra.AstraClipOpsError, "Linked project folders"):
            astra.build_review(linked)

    def test_report_output_symlink_rejected(self):
        linked = self.base / "linked-report"
        target = self.base / "real-report"
        target.mkdir()
        linked.symlink_to(target, target_is_directory=True)
        with self.assertRaises(SystemExit):
            astra.main([str(self.project), "--out", str(linked)])
        self.assertEqual(list(target.iterdir()), [])

    def test_report_directory_must_be_outside_project_and_empty(self):
        with self.assertRaises(SystemExit):
            astra.main([str(self.project), "--out", str(self.project / "nested")])

    def test_markdown_says_not_approved(self):
        report = astra.build_review(self.project, generated_count=0)
        markdown = astra.render_markdown(report)
        self.assertIn("HUMAN REVIEW REQUIRED", markdown)
        self.assertIn("Checks verified / unresolved", markdown)
        self.assertIn("No project data was changed", markdown)


if __name__ == "__main__":
    unittest.main()
