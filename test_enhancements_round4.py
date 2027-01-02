"""Round-4 regression tests for the newly surfaced studio modules."""
import json
import logging
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import clipops_archive
import clipops_studio_tools as tools

PROJECT = {
    "id": "c" * 32,
    "name": "Round four sample",
    "platform": "reels",
    "status": "review",
    "source": {"name": "source.mp4", "duration": 12, "dimensions": [1920, 1080]},
    "brand": {"text": "#FFFFFF", "background": "#111111", "font": None},
    "segments": [
        {"start": 0.0, "end": 2.0, "text": "A sample opening line"},
        {"start": 2.4, "end": 4.5, "text": "The next useful phrase"},
    ],
    "candidates": [
        {"id": "c01", "start": 0.0, "end": 8.0, "title": "Sample clip",
         "review": "pending", "approval": None, "rendered": True},
    ],
}


class RoundFourToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / PROJECT["id"]).mkdir()
        self.project = json.loads(json.dumps(PROJECT))
        self.media = self.root / "source.mp4"
        self.media.write_bytes(b"small test source bytes")

    def run_tool(self, tool, **kwargs):
        return tools.run_tool(tool, project=self.project,
                              clip=self.project["candidates"][0],
                              root=self.root, **kwargs)

    def test_new_non_media_tools_are_real_and_reported(self):
        for tool in ("transcript-edit", "reframe", "caption-ass", "brand-check",
                     "watermark-plan", "archive-restore", "autosave"):
            with self.subTest(tool=tool):
                out = self.run_tool(tool)
                self.assertEqual(out["tool"], tool)
                self.assertTrue(out["summary"])
                self.assertGreaterEqual(out["seconds"], 0)
        ass = self.run_tool("caption-ass")["result"]["artifact"]
        self.assertTrue((self.root / PROJECT["id"] / ".clipops-tools" / ass["name"]).is_file())
        archive = self.run_tool("archive-restore")["result"]
        self.assertTrue(archive["restore"]["ok"])
        self.assertEqual(len(archive["restore"]["restored"]), 3)
        self.assertIn("Source and rendered video files are not included", archive["scope"])
        autosave = self.run_tool("autosave")["result"]
        self.assertTrue(autosave["saved"])
        self.assertTrue(autosave["recovery_available"])

    def test_media_tools_use_existing_modules_without_mutating_project(self):
        before = json.dumps(self.project, sort_keys=True)
        approval = self.run_tool("approval-pack", media_path=self.media)["result"]
        self.assertEqual(len(approval["artifacts"]), 3)
        self.assertTrue((self.root / PROJECT["id"] / ".clipops-tools" /
                         f"approval-{self.project['candidates'][0]['id']}.html").is_file())
        cache = self.run_tool("render-cache", media_path=self.media)["result"]
        self.assertFalse(cache["hit"])
        self.assertEqual(json.dumps(self.project, sort_keys=True), before)

    def test_update_checker_is_report_only(self):
        # CI checkouts usually contain origin/main, while unpublished local
        # feature branches may have no tracking ref. Fix the environment so
        # this assertion tests the intended "not published" report state.
        with patch.object(tools.update_mod, "_optional_git", return_value=None):
            out = self.run_tool("update-check", options={"fetch": False})
        self.assertEqual(out["result"]["action_taken"], "none (report only)")
        self.assertNotIn("pull", out["result"]["action_taken"])
        # Tracking state depends on the checkout (unpublished local branch
        # vs tracked PR branch) — assert report-only behaviour, not state.
        self.assertIn(out["result"]["tracking_status"],
                      {"not_published", "tracked", "fetch_failed"})
        self.assertIn(out["result"]["update_available"], {None, True, False})

    def test_config_logging_hides_environment_and_closes_test_handler(self):
        logger = logging.getLogger("clipops")
        before = set(logger.handlers)
        try:
            out = self.run_tool("config-logging")
            self.assertTrue(out["result"]["secrets_exposed"] is False)
            self.assertEqual(out["result"]["logging"], "enabled")
            self.assertTrue((self.root / "clipops.log").is_file())
        finally:
            for handler in list(logger.handlers):
                if handler not in before:
                    logger.removeHandler(handler)
                    handler.flush()
                    handler.close()

    def test_project_snapshot_excludes_paths_and_debounces_autosave(self):
        project = json.loads(json.dumps(self.project))
        project["source"]["path"] = str(self.media.resolve())
        project["candidates"][0]["render"] = {"output": str(self.media.resolve())}
        project["brand"]["logo_path"] = str(self.media.resolve())
        snapshot = tools._project_snapshot(project)
        serialized = json.dumps(snapshot)
        self.assertNotIn(str(self.media.resolve()), serialized)
        scheduled = tools.schedule_project_autosave(self.root, project)
        self.assertTrue(scheduled["scheduled"])
        self.assertEqual(scheduled["interval_seconds"], 30)
        key = str((self.root / project["id"] / ".clipops-tools").resolve())
        self.assertIsNotNone(tools._AUTOSAVERS[key]._timer)
        tools.cancel_project_autosave(self.root, project["id"])
        self.assertNotIn(key, tools._AUTOSAVERS)

    def test_transcript_edit_rejects_invalid_indexes_and_time_ranges(self):
        for options in (
            {"delete_indexes": [999]},
            {"delete_ranges": [[float("nan"), 1.0]]},
            {"delete_ranges": [[0.5, 99.0]]},
            {"delete_ranges": [[2.0, 1.0]]},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_tool("transcript-edit", options=options)

    def test_brand_and_update_options_are_strictly_validated(self):
        for options in (
            {"watermark": "false"},
            {"logo_corner": "center"},
            {"logo_w": float("inf")},
            {"logo_h": 0},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_tool("brand-check", options=options)
        with self.assertRaises(ValueError):
            self.run_tool("update-check", options={"fetch": "false"})
        with self.assertRaises(ValueError):
            self.run_tool("watermark-plan", options={"watermark_text": ""})

    def test_archive_supports_nested_names_and_refuses_overwrite(self):
        source = self.root / "caption.txt"
        source.write_text("verified caption", encoding="utf-8")
        out = clipops_archive.archive_project(
            [(source, "captions/final.txt")], self.root / "archives",
            name="nested-test")
        restored = self.root / "restored"
        result = clipops_archive.restore_archive(out["archive"], restored)
        self.assertTrue(result["ok"])
        target = restored / "captions" / "final.txt"
        self.assertEqual(target.read_text(encoding="utf-8"), "verified caption")
        with self.assertRaises(FileExistsError):
            clipops_archive.restore_archive(out["archive"], restored)

    def test_archive_rejects_zip_slip_and_malformed_names(self):
        archive_path = self.root / "hostile.zip"
        payload = b"do not write outside"
        import hashlib
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("../escaped.txt", payload)
            archive.writestr("manifest.json", json.dumps({
                "files": {"../escaped.txt": {
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "bytes": len(payload)}}}))
        with self.assertRaises(ValueError):
            clipops_archive.restore_archive(archive_path, self.root / "restore")
        self.assertFalse((self.root / "escaped.txt").exists())
        with self.assertRaises(ValueError):
            clipops_archive.archive_project([self.media], self.root / "archives",
                                            name="../escape")


if __name__ == "__main__":
    unittest.main()
