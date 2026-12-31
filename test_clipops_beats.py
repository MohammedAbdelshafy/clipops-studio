"""Regression coverage for source-anchored ClipOps beat storyboards."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import clipops_beats
import clipops_studio_tools


class BeatStoryboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source.mp4"
        self.source.write_bytes(b"synthetic media bytes")

    def cues(self):
        return [
            {
                "start": 0.0, "end": 2.0, "text": "Keep the original hook.",
                "words": [
                    {"id": "w-hook", "start": 0.0, "end": 0.5, "word": "Keep"},
                    {"id": "w-original", "start": 0.5, "end": 1.1, "word": "the original"},
                    {"id": "w-hook-end", "start": 1.1, "end": 2.0, "word": "hook."},
                ],
            },
            {"start": 2.1, "end": 3.0, "text": "Then the explanation continues"},
            {"start": 4.0, "end": 6.0, "text": "Finally we reach the conclusion."},
        ]

    def plan(self, clip=None):
        return clipops_beats.build_storyboard_plan(
            self.cues(), source_duration=10, clip=clip, source_name="source.mp4"
        )

    def test_beats_anchor_to_original_word_or_cue_ids(self):
        plan = self.plan()
        self.assertGreaterEqual(len(plan["beats"]), 2)
        self.assertEqual(plan["beats"][0]["anchor_id"], "w-hook")
        self.assertEqual(plan["beats"][0]["anchor_type"], "word")
        self.assertEqual(plan["beats"][0]["visual_direction"]["motion_recipe"], "opening_phrase_reveal")
        self.assertIn("Keep the original hook", plan["beats"][0]["visual_direction"]["what_moves"])
        self.assertTrue(all(beat["id"].startswith("beat_") for beat in plan["beats"]))
        self.assertFalse(plan["edits_applied"])
        self.assertFalse(plan["final_video_rendered"])

    def test_removed_ranges_map_source_time_to_shortened_timeline(self):
        plan = self.plan({
            "id": "c01", "start": 0, "end": 8, "remove_ranges": [[3, 4]]
        })
        final_beat = next(beat for beat in plan["beats"] if beat["source_start"] == 4.0)
        self.assertEqual(final_beat["timeline_start"], 3.0)
        self.assertEqual(final_beat["visible_ranges"][0]["source_start"], 4.0)
        self.assertEqual(final_beat["visible_ranges"][0]["timeline_start"], 3.0)
        self.assertEqual(plan["timeline_duration"], 7.0)

    def test_plan_splits_on_sentence_pause_and_removed_intervals(self):
        plan = self.plan({"id": "c01", "start": 0, "end": 8, "remove_ranges": [[3, 4]]})
        self.assertEqual(len(plan["beats"]), 3)
        self.assertNotEqual(plan["beats"][0]["id"], plan["beats"][1]["id"])
        self.assertEqual(plan["beats"][1]["source_end"], 3.0)
        self.assertEqual(plan["beats"][2]["source_start"], 4.0)

    def test_cut_ranges_match_editor_disjoint_and_minimum_keep_contract(self):
        for cuts in ([[1.0, 2.0], [1.5, 2.5]], [[0.0, 9.9]]):
            with self.subTest(cuts=cuts), self.assertRaises(ValueError):
                self.plan({"id": "c01", "start": 0, "end": 10, "remove_ranges": cuts})
        with self.assertRaises(ValueError):
            self.plan({"id": "c01", "start": 0, "end": 10,
                       "remove_ranges": [[1.0, 2.0]] * 13})

    def test_partial_cut_is_flagged_not_silently_rewritten(self):
        plan = clipops_beats.build_storyboard_plan(
            [{"start": 0, "end": 2, "text": "A complete thought."}],
            source_duration=5,
            clip={"id": "c01", "start": 0, "end": 3, "remove_ranges": [[0.5, 0.7]]},
        )
        beat = plan["beats"][0]
        self.assertIn("A removed interval intersects", " ".join(beat["warnings"]))
        self.assertEqual(beat["text"], "A complete thought.")

    def test_deterministic_ids_survive_edl_position_changes(self):
        first = self.plan()
        second = self.plan({"id": "c01", "start": 0, "end": 8, "remove_ranges": [[3, 4]]})
        first_ids = {beat["anchor_id"]: beat["id"] for beat in first["beats"]}
        second_ids = {beat["anchor_id"]: beat["id"] for beat in second["beats"]}
        self.assertEqual(first_ids["w-hook"], second_ids["w-hook"])

    def test_cache_fingerprint_changes_with_settings_source_or_dependencies(self):
        beat = self.plan()["beats"][0]
        key = clipops_beats.beat_render_cache_key(self.source, beat, {"caption": "bold"})
        changed = clipops_beats.beat_render_cache_key(self.source, beat, {"caption": "minimal"})
        self.assertNotEqual(key, changed)
        changed_motion = dict(beat, visual_direction={
            "motion_recipe": "opening_phrase_reveal",
            "what_moves": "Use a different title reveal",
        })
        self.assertNotEqual(
            key,
            clipops_beats.beat_render_cache_key(self.source, changed_motion, {"caption": "bold"}),
        )
        self.source.write_bytes(b"updated source bytes")
        changed_source = clipops_beats.beat_render_cache_key(self.source, beat, {"caption": "bold"})
        self.assertNotEqual(key, changed_source)
        invalid = dict(beat, transition_dependencies=["beat_other"])
        self.assertNotEqual(
            changed_source,
            clipops_beats.beat_render_cache_key(self.source, invalid, {"caption": "bold"}),
        )

    def test_frame_cache_hashes_source_once_for_many_beats(self):
        plan = self.plan()
        output = self.root / "storyboards" / plan["plan_id"]
        from PIL import Image

        def fake_extract(_source, _timestamp, target, **_kwargs):
            Image.new("RGB", (2, 2), "black").save(target, format="JPEG")

        with patch.object(clipops_beats, "hash_file", return_value="a" * 64) as digest, \
             patch.object(clipops_beats, "_extract_frame", side_effect=fake_extract):
            result = clipops_beats.write_storyboard(self.source, plan, output)
        self.assertGreater(result["beat_count"], 1)
        self.assertEqual(digest.call_count, 1)

    def test_duplicate_source_word_ids_do_not_collide_beat_ids(self):
        cues = [
            {"start": 0, "end": 1, "text": "First.", "words": [
                {"id": "duplicate", "start": 0, "end": 1, "word": "First."}]},
            {"start": 2, "end": 3, "text": "Second.", "words": [
                {"id": "duplicate", "start": 2, "end": 3, "word": "Second."}]},
        ]
        plan = clipops_beats.build_storyboard_plan(cues, source_duration=4)
        ids = [beat["id"] for beat in plan["beats"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_candidate_boundary_clip_is_flagged_and_ranges_are_clamped(self):
        plan = clipops_beats.build_storyboard_plan(
            [{"start": 0, "end": 4, "text": "The full sentence."}],
            source_duration=5,
            clip={"id": "c01", "start": 1, "end": 3, "remove_ranges": []},
        )
        beat = plan["beats"][0]
        self.assertEqual(beat["source_ranges"], [[1.0, 3.0]])
        self.assertIn("candidate boundary trims", " ".join(beat["warnings"]))

    def test_beat_video_previews_cache_independently_and_invalidate_on_settings(self):
        plan = self.plan({"id": "c01", "start": 0, "end": 8, "remove_ranges": [[3, 4]]})
        output = self.root / "storyboards" / plan["plan_id"]
        settings = {
            "style": "podcast", "platform": "shorts",
            "resolution": 720, "framing": "contain",
            "brand": {}, "speaker_positions": {},
            "cleanup": False, "push_in": False, "encoder": "cpu",
        }
        calls = []

        def fake_render(source, target, start, end, segments, **kwargs):
            calls.append({"start": start, "end": end, "settings": kwargs})
            Path(target).write_bytes(b"synthetic-mp4")
            Path(target).with_suffix(".srt").write_text("1\\n00:00:00,000 --> 00:00:00,100\\nPreview\\n")
            Path(target).with_suffix(".vtt").write_text("WEBVTT\\n")
            return {"duration": end - start, "dimensions": [720, 1280], "encoder": "libx264"}

        first = clipops_beats.render_beat_previews(
            self.source, plan, self.cues(), output, settings, render_fn=fake_render
        )
        self.assertEqual(first["rendered_count"], first["beat_count"])
        self.assertEqual(first["cached_count"], 0)
        self.assertEqual(first["failure_count"], 0)
        self.assertEqual(len(calls), first["beat_count"])
        self.assertTrue(all("remove_ranges" in call["settings"] for call in calls))

        second_plan = self.plan({"id": "c01", "start": 0, "end": 8, "remove_ranges": [[3, 4]]})
        second = clipops_beats.render_beat_previews(
            self.source, second_plan, self.cues(), output, settings, render_fn=fake_render
        )
        self.assertEqual(second["cached_count"], first["beat_count"])
        self.assertEqual(second["rendered_count"], 0)
        self.assertEqual(len(calls), first["beat_count"])
        self.assertTrue(all(beat.get("preview_video") for beat in second_plan["beats"]))

        changed = {**settings, "style": "gaming"}
        third_plan = self.plan({"id": "c01", "start": 0, "end": 8, "remove_ranges": [[3, 4]]})
        third = clipops_beats.render_beat_previews(
            self.source, third_plan, self.cues(), output, changed, render_fn=fake_render
        )
        self.assertEqual(third["rendered_count"], first["beat_count"])
        self.assertEqual(len(calls), first["beat_count"] * 2)
        self.assertFalse(third["approved"])
        self.assertFalse(third["final_export"])

        calls_before_transcript_change = len(calls)
        revised_cues = self.cues()
        revised_cues[0] = {
            **revised_cues[0],
            "text": "A revised opening hook with different caption text.",
        }
        fourth_plan = self.plan({"id": "c01", "start": 0, "end": 8, "remove_ranges": [[3, 4]]})
        fourth = clipops_beats.render_beat_previews(
            self.source, fourth_plan, revised_cues, output, settings, render_fn=fake_render
        )
        self.assertEqual(fourth["rendered_count"], 1)
        self.assertEqual(fourth["cached_count"], first["beat_count"] - 1)
        self.assertEqual(len(calls), calls_before_transcript_change + 1)

    def test_storyboard_preview_is_local_cached_and_html_escaped(self):
        plan = clipops_beats.build_storyboard_plan(
            [{"start": 0, "end": 2, "text": "<script>alert(1)</script> spoken words"}],
            source_duration=5,
        )
        output = self.root / "storyboards" / plan["plan_id"]

        def fake_extract(_source, _timestamp, target, **_kwargs):
            from PIL import Image
            Image.new("RGB", (2, 2), "black").save(target, format="JPEG")

        with patch.object(clipops_beats, "_extract_frame", side_effect=fake_extract) as extract:
            first = clipops_beats.write_storyboard(self.source, plan, output)
            second_plan = clipops_beats.build_storyboard_plan(
                [{"start": 0, "end": 2, "text": "<script>alert(1)</script> spoken words"}],
                source_duration=5,
            )
            second = clipops_beats.write_storyboard(self.source, second_plan, output)

        page = Path(first["index"]).read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("default-src 'none'", page)
        self.assertEqual(first["frame_count"], 1)
        self.assertEqual(second["cached_frames"], 1)
        self.assertEqual(extract.call_count, 1)
        self.assertTrue(Path(first["manifest"]).is_file())

    def test_tool_integration_is_review_only_and_keeps_project_unchanged(self):
        project_id = "a" * 32
        (self.root / project_id).mkdir()
        project = {
            "id": project_id,
            "name": "Storyboard fixture",
            "platform": "reels",
            "style": "podcast",
            "source": {
                "name": "source.mp4", "duration": 10,
                "dimensions": [1920, 1080],
            },
            "brand": {},
            "segments": self.cues(),
            "candidates": [{
                "id": "c01", "start": 0, "end": 8,
                "remove_ranges": [[3, 4]], "title": "Sample",
            }],
        }
        before = json.dumps(project, sort_keys=True)

        def fake_extract(_source, _timestamp, target, **_kwargs):
            Path(target).write_bytes(b"local jpeg fixture")

        with patch.object(clipops_beats, "_extract_frame", side_effect=fake_extract):
            response = clipops_studio_tools.run_tool(
                "storyboard", project=project, clip=project["candidates"][0],
                root=self.root, media_path=self.source,
            )

        result = response["result"]
        self.assertEqual(response["tool"], "storyboard")
        self.assertGreater(result["beat_count"], 0)
        self.assertFalse(result["edits_applied"])
        self.assertFalse(result["final_video_rendered"])
        self.assertEqual(result["external_calls"], 0)
        self.assertEqual(json.dumps(project, sort_keys=True), before)
        self.assertEqual({item["name"].split(".")[-1] for item in result["artifacts"]}, {"html", "json"})


if __name__ == "__main__":
    unittest.main()
