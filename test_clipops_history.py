"""Regression tests for the private, revision-guarded project history."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import clipops_history
import pilot


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.source = base / "source.mp4"
        self.source.write_bytes(b"fake-source-placeholder")
        self.transcript = base / "transcript.json"
        self.transcript.write_text(json.dumps({"segments": [
            {"start": 0, "end": 5, "text": "Original transcript line."},
        ]}), encoding="utf-8")
        self.root = base / "projects"
        with patch.object(pilot.pilot_qc, "validate_source", return_value={
            "duration": 10.0, "dimensions": [1920, 1080], "has_audio": True
        }), patch.object(pilot.pilot_intelligence, "rank_candidates", return_value=[
            {"start": 0, "end": 5, "title": "Original title", "description": "", "cta": "", "score": 70}
        ]):
            self.project_id = pilot.create_project(
                self.source, self.root, transcript=self.transcript, rights=True
            )
            pilot.process_project(self.root, self.project_id, render_count=0)

    def test_undo_redo_candidate_metadata_and_ranges(self):
        before = pilot.get_project(self.root, self.project_id)
        clip_before = before["candidates"][0]
        timing = {"start": clip_before["start"], "end": clip_before["end"],
                  "remove_ranges": clip_before.get("remove_ranges", []),
                  "punch_ins": clip_before.get("punch_ins", [])}
        after = pilot.edit_project(
            self.root, self.project_id, candidate_id=clip_before["id"],
            title="Revised title", start=0.2,
            expected_timing=timing,
        )
        self.assertEqual(after["candidates"][0]["title"], "Revised title")
        self.assertEqual(after["candidates"][0]["start"], 0.2)
        summary = clipops_history.summary(self.root, self.project_id)
        self.assertEqual(summary["undo_count"], 1)
        undone = clipops_history.restore(
            self.root, self.project_id, "undo",
            expected_revision=summary["revision"],
        )
        self.assertEqual(undone["project"]["candidates"][0]["title"], "Original title")
        self.assertEqual(undone["project"]["candidates"][0]["start"], 0.0)
        self.assertFalse(undone["project"]["candidates"][0]["rendered"])
        self.assertEqual(undone["project"]["candidates"][0]["review"], "pending")
        redone = clipops_history.restore(
            self.root, self.project_id, "redo",
            expected_revision=undone["revision"],
        )
        self.assertEqual(redone["project"]["candidates"][0]["title"], "Revised title")
        self.assertEqual(redone["project"]["candidates"][0]["start"], 0.2)
        self.assertFalse(redone["project"]["candidates"][0]["rendered"])
        self.assertEqual(redone["project"]["candidates"][0]["review"], "pending")

    def test_undo_refuses_stale_revision(self):
        project = pilot.get_project(self.root, self.project_id)
        clip = project["candidates"][0]
        timing = {"start": clip["start"], "end": clip["end"],
                  "remove_ranges": clip.get("remove_ranges", []),
                  "punch_ins": clip.get("punch_ins", [])}
        pilot.edit_project(
            self.root, self.project_id, candidate_id=clip["id"],
            title="One", expected_timing=timing,
        )
        summary = clipops_history.summary(self.root, self.project_id)
        # Make a newer edit by another actor.
        latest = pilot.get_project(self.root, self.project_id)
        latest_clip = latest["candidates"][0]
        latest_timing = {"start": latest_clip["start"], "end": latest_clip["end"],
                         "remove_ranges": latest_clip.get("remove_ranges", []),
                         "punch_ins": latest_clip.get("punch_ins", [])}
        pilot.edit_project(
            self.root, self.project_id, candidate_id=clip["id"],
            title="Two", expected_timing=latest_timing,
        )
        with self.assertRaisesRegex(ValueError, "Project changed since history inspection"):
            clipops_history.restore(
                self.root, self.project_id, "undo",
                expected_revision=summary["revision"],
            )
        self.assertEqual(
            pilot.get_project(self.root, self.project_id)["candidates"][0]["title"], "Two"
        )

    def test_new_edit_clears_redo_branch(self):
        project = pilot.get_project(self.root, self.project_id)
        clip = project["candidates"][0]
        timing = {"start": clip["start"], "end": clip["end"],
                  "remove_ranges": clip.get("remove_ranges", []),
                  "punch_ins": clip.get("punch_ins", [])}
        pilot.edit_project(
            self.root, self.project_id, candidate_id=clip["id"],
            title="First", expected_timing=timing,
        )
        summary = clipops_history.summary(self.root, self.project_id)
        undone = clipops_history.restore(
            self.root, self.project_id, "undo", expected_revision=summary["revision"]
        )
        self.assertEqual(undone["redo_count"], 1)
        current = pilot.get_project(self.root, self.project_id)
        clip = current["candidates"][0]
        timing = {"start": clip["start"], "end": clip["end"],
                  "remove_ranges": clip.get("remove_ranges", []),
                  "punch_ins": clip.get("punch_ins", [])}
        pilot.edit_project(
            self.root, self.project_id, candidate_id=clip["id"],
            title="New branch", expected_timing=timing,
        )
        summary = clipops_history.summary(self.root, self.project_id)
        self.assertEqual(summary["redo_count"], 0)


    def test_transcript_undo_redo_restores_immutable_file_content(self):
        before = pilot.get_project(self.root, self.project_id)
        original_rows = before["segments"]
        original_digest = __import__("hashlib").sha256(json.dumps(
            original_rows, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
        old_transcript_name = pilot.load_json(
            pilot.project_dir(self.root, self.project_id) / pilot.PROJECT_FILE
        )["transcript_file"]
        revised_rows = [dict(row) for row in original_rows]
        revised_rows[0]["text"] = "Corrected transcript sentence."
        updated = pilot.edit_project(
            self.root, self.project_id, segments=revised_rows,
            expected_transcript_sha256=original_digest,
        )
        self.assertEqual(updated["segments"], revised_rows)
        old_transcript_path = pilot.project_dir(self.root, self.project_id) / old_transcript_name
        self.assertFalse(old_transcript_path.exists(), "normal housekeeping should collect the superseded transcript")
        summary = clipops_history.summary(self.root, self.project_id)
        undone = clipops_history.restore(
            self.root, self.project_id, "undo", expected_revision=summary["revision"]
        )
        self.assertEqual(undone["project"]["segments"], original_rows)
        restored_state = pilot.load_json(
            pilot.project_dir(self.root, self.project_id) / pilot.PROJECT_FILE
        )
        self.assertNotEqual(restored_state["transcript_file"], old_transcript_name)
        self.assertTrue((pilot.project_dir(self.root, self.project_id) /
                         restored_state["transcript_file"]).is_file())
        redone = clipops_history.restore(
            self.root, self.project_id, "redo", expected_revision=undone["revision"]
        )
        self.assertEqual(redone["project"]["segments"], revised_rows)

    def test_failed_project_save_rolls_back_history_index(self):
        project = pilot.get_project(self.root, self.project_id)
        clip = project["candidates"][0]
        timing = {"start": clip["start"], "end": clip["end"],
                  "remove_ranges": clip.get("remove_ranges", []),
                  "punch_ins": clip.get("punch_ins", [])}
        with patch.object(pilot, "save_state", side_effect=OSError("simulated disk failure")):
            with self.assertRaisesRegex(OSError, "simulated disk failure"):
                pilot.edit_project(
                    self.root, self.project_id, candidate_id=clip["id"],
                    title="Must not commit", expected_timing=timing,
                )
        summary = clipops_history.summary(self.root, self.project_id)
        self.assertEqual(summary["undo_count"], 0)
        self.assertEqual(
            pilot.get_project(self.root, self.project_id)["candidates"][0]["title"],
            "Original title",
        )
        snapshot_dir = pilot.project_dir(self.root, self.project_id) / ".clipops-history" / "snapshots"
        self.assertEqual(list(snapshot_dir.glob("*.json.gz")), [])

    def test_history_rejects_linked_history_path(self):
        directory = pilot.project_dir(self.root, self.project_id)
        link = directory / ".clipops-history"
        link.symlink_to(Path(self.tmp.name), target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "linked directory"):
            clipops_history.summary(self.root, self.project_id)


if __name__ == "__main__":
    unittest.main()
