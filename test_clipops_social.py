"""Social + Meta + looping tests (synthetic fixtures only, 2026-12-31)."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


class ProfileValidationTest(unittest.TestCase):
    def test_profiles_have_sources_and_safe_zones(self):
        from clipops_social import PROFILES
        self.assertEqual(set(PROFILES), {"instagram_reels", "facebook_reels",
                                         "tiktok", "youtube_shorts"})
        for profile in PROFILES.values():
            self.assertTrue(profile["source"]["checked"])
            self.assertGreater(profile["safe_zone"]["bottom"], 0.2)
        self.assertEqual(PROFILES["instagram_reels"]["safe_zone"]["top"], 0.14)
        self.assertEqual(PROFILES["youtube_shorts"]["duration"]["max_s"], 180)

    def test_validation_warnings(self):
        from clipops_social import validate_clip_plan
        bad = validate_clip_plan("youtube_shorts", width=1920, height=1080,
                                 duration_s=200, caption_y=0.9,
                                 has_captions=False, hook_at_s=9)
        codes = {w["code"] for w in bad["warnings"]}
        self.assertFalse(bad["ok"])
        self.assertTrue({"aspect", "too_long", "no_captions", "late_hook",
                         "caption_in_safe_zone_violation"} <= codes)
        good = validate_clip_plan("instagram_reels", duration_s=45,
                                  caption_y=0.60)
        self.assertTrue(good["ok"])
        self.assertNotIn("caption_in_safe_zone_violation",
                         {w["code"] for w in good["warnings"]})
        with self.assertRaises(ValueError):
            validate_clip_plan("myspace")


class SocialPackTest(unittest.TestCase):
    def test_pack_en_arabic_source(self):
        from clipops_social import build_social_pack
        pack = build_social_pack(
            title="سر التسويق", topic="تسويق محتوى", locale="Cairo, Egypt",
            transcript="إزاي تزود مبيعاتك ٣ مرات؟ السر في أول خطوة لازم تعملها.",
            duration_s=40)
        self.assertFalse(pack["posted"])
        self.assertTrue(pack["arabic_source"])
        ig = pack["variants"]["instagram_reels"]
        self.assertIn("إزاي", ig["caption_ar"])
        self.assertIn("from Arabic source", ig["caption_ar_status"])
        self.assertLessEqual(len(ig["hashtags"]["combined"]),
                             ig["hashtags"]["cap"])
        self.assertIn("#cairo", ig["hashtags"]["local"])
        self.assertTrue(ig["cover_text"])
        self.assertEqual(set(pack["variants"]),
                         {"instagram_reels", "facebook_reels", "tiktok",
                          "youtube_shorts"})

    def test_pack_arabic_template_flagged_without_source(self):
        from clipops_social import build_social_pack
        pack = build_social_pack(
            title="Grow your clinic bookings", topic="clinic marketing",
            transcript="Stop losing bookings. Here is the 3 step fix today.")
        ig = pack["variants"]["instagram_reels"]
        self.assertIn("needs translation", ig["caption_ar_status"])
        self.assertIn(ig["hook_line"], ig["caption_en"])


class MetricsLoopTest(unittest.TestCase):
    def _csv(self, n=12):
        lines = ["platform,clip,views,likes,comments,shares,saves,"
                 "watch_through,hook_type,duration_s"]
        for i in range(n):
            hook = "question" if i % 2 == 0 else "warning"
            views = 1000 + i * 10
            engage = 200 if hook == "question" else 50
            lines.append(f"instagram_reels,clip{i},{views},{engage},10,5,5,"
                         f"70,{hook},30")
        return "\n".join(lines)

    def test_parse_and_analyze_with_weights(self):
        from clipops_social import analyze_metrics, apply_weights, \
            parse_metrics_csv
        rows, errors = parse_metrics_csv(self._csv())
        self.assertEqual((len(rows), errors), (12, []))
        result = analyze_metrics(rows)
        self.assertEqual(result["by_hook_type"]["question"]["n"], 6)
        # n=6 per hook < 10: insufficient, neutral weights, warned.
        self.assertFalse(result["by_hook_type"]["question"]["sufficient"])
        self.assertEqual(result["weights"]["hook_type"]["question"], 1.0)
        self.assertTrue(any("insufficient" in w for w in result["warnings"]))
        ranked = apply_weights(
            [{"score": 10, "start": 0, "end": 30, "hook_type": "question"}],
            result["weights"])
        self.assertEqual(ranked[0]["weighted_score"], 10)

    def test_sufficient_sample_ranks_and_clamps(self):
        from clipops_social import analyze_metrics, parse_metrics_csv
        rows, _ = parse_metrics_csv(self._csv(n=24))
        result = analyze_metrics(rows)
        self.assertTrue(result["by_hook_type"]["question"]["sufficient"])
        self.assertGreater(result["weights"]["hook_type"]["question"], 1.0)
        self.assertLessEqual(result["weights"]["hook_type"]["question"], 1.2)
        self.assertTrue(result["insights"])
        self.assertIn("not proof", result["insights"][0]["note"])

    def test_parse_errors(self):
        from clipops_social import parse_metrics_csv
        rows, errors = parse_metrics_csv("platform,likes\nig,3")
        self.assertEqual(rows, [])
        self.assertIn("views", errors[0])
        rows, errors = parse_metrics_csv(
            "platform,views\ninstagram_reels,abc\ntiktok,500")
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(errors), 1)


class MetaPackTest(unittest.TestCase):
    def test_manifest_approval_gate_closed(self):
        from clipops_social import build_meta_pack
        pack = build_meta_pack(title="Clinic bookings fix",
                               transcript="Stop losing bookings today.",
                               duration_s=40)
        manifest = pack["manifest"]
        self.assertTrue(manifest["dry_run"])
        self.assertFalse(manifest["publish"])
        self.assertEqual(manifest["api_calls"], 0)
        self.assertTrue(manifest["approval"]["required"])
        self.assertFalse(manifest["approval"]["approved"])
        self.assertFalse(manifest["approval"]["rights_confirmed"])
        self.assertIn("dry_run", pack["manifest_json"])
        self.assertTrue(pack["differences"])
        self.assertTrue(pack["cross_post_checklist"])

    def test_ad_readiness(self):
        from clipops_social import ad_readiness_check
        ok = ad_readiness_check(has_captions=True, hook_at_s=1, caption_y=0.6)
        self.assertTrue(ok["ready"])
        bad = ad_readiness_check(has_captions=False, caption_y=0.9,
                                 disclaimer=True)
        self.assertFalse(bad["ready"])
        self.assertIn("not a Meta policy", bad["note"])


class LoopingTest(unittest.TestCase):
    CUES = [{"start": 0, "end": 5, "text": "The secret is the first step."},
            {"start": 5, "end": 10, "text": "Most people skip the setup."},
            {"start": 10, "end": 15, "text": "So remember the secret first step."}]

    def test_loop_score_callback_beats_unrelated(self):
        from clipops_social import loop_score
        good = loop_score(self.CUES)
        bad = loop_score(text="Welcome to the show today. "
                              "And that is all, goodbye everyone.")
        self.assertGreater(good["loop_score"], bad["loop_score"])
        self.assertTrue(good["components"]["callback_ending"])
        self.assertIn("not a", good["note"])

    def test_find_loop_point(self):
        from clipops_social import find_loop_point
        point = find_loop_point(self.CUES, min_seconds=8)
        self.assertEqual(point["end"], 15)
        with self.assertRaises(ValueError):
            find_loop_point(self.CUES[:1])

    def test_loop_command_guardrails_and_filter(self):
        from clipops_social import loop_render_command
        cmd = loop_render_command("in.mp4", "out.mp4", duration_s=10,
                                  crossfade_s=0.5)
        joined = " ".join(cmd)
        self.assertIn("xfade=transition=fade:duration=0.500:offset=9.000", joined)
        self.assertIn("acrossfade=d=0.500", joined)
        self.assertIn("-protocol_whitelist", cmd)
        with self.assertRaises(ValueError):
            loop_render_command("in.mp4", "out.mp4", duration_s=2)
        with self.assertRaises(ValueError):
            loop_render_command("in.mp4", "out.mp4", duration_s=10,
                                crossfade_s=3)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_real_synthetic_loop_render(self):
        from clipops_social import render_loop
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src.mp4"
            out = Path(tmp) / "loop.mp4"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi",
                 "-i", "testsrc2=size=360x640:rate=30:duration=6",
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                 "-shortest", "-y", str(src)], check=True,
                capture_output=True, timeout=120)
            report = render_loop(src, out, duration_s=6, crossfade_s=0.5)
            self.assertTrue(out.is_file())
            self.assertGreater(report["bytes"], 0)
            self.assertEqual(report["output_duration_s"], 5.5)


class StudioWiringTest(unittest.TestCase):
    def test_tools_registered_and_dispatch(self):
        from clipops_studio_tools import TOOLS, run_tool
        for tool in ("social-pack", "meta-pack", "loop-plan"):
            self.assertIn(tool, TOOLS)
        project = {"id": "a" * 32, "name": "Demo", "platform": "reels",
                   "segments": LoopingTest.CUES, "candidates": []}
        clip = {"id": "c1", "start": 0, "end": 15, "title": "Secret step"}
        social = run_tool("social-pack", project=project, clip=clip,
                          options={})
        self.assertIn("instagram_reels", social["result"]["variants"])
        meta = run_tool("meta-pack", project=project, clip=clip, options={})
        self.assertFalse(meta["result"]["manifest"]["publish"])
        loop = run_tool("loop-plan", project=project, clip=clip, options={})
        self.assertIn("loop_score", loop["result"]["score"])
        self.assertFalse(loop["result"]["rendered"])


class AuditFixesTest(unittest.TestCase):
    """PR #41 audit P1/P2 regressions (2026-12-31)."""

    def test_srt_vtt_sort_and_clamp_overlaps(self):
        from clipops_accessibility import to_srt, to_vtt, validate_cues
        cues = [{"start": 2.9, "end": 5, "text": "b"},
                {"start": 0, "end": 3, "text": "a"}]
        srt = to_srt(cues)
        self.assertLess(srt.index("a"), srt.index("b"))
        self.assertIn("00:00:03,000 --> 00:00:05,000", srt)
        self.assertTrue(to_vtt(cues).startswith("WEBVTT"))
        self.assertEqual(cues[0]["start"], 2.9)  # inputs not mutated
        with self.assertRaises(ValueError):
            validate_cues([{"start": 2, "end": 1, "text": "x"}])
        with self.assertRaises(ValueError):
            validate_cues([{"start": 0, "end": 1, "text": "  "}])

    def test_ass_newline_injection_and_time_validation(self):
        from clipops_caption_styles import build_ass
        ass = build_ass([{"start": 0, "end": 2, "text": "hi\nDialogue: fake",
                          "words": [{"word": "hi\nDialogue: fake",
                                     "start": 0, "end": 1}]}], style="karaoke")
        self.assertEqual(sum(1 for ln in ass.splitlines()
                             if ln.startswith("Dialogue:")), 1)
        self.assertIn(r"line1\Nline2", build_ass(
            [{"start": 0, "end": 2, "text": "line1\nline2"}]))
        with self.assertRaises(ValueError):
            build_ass([{"start": 2, "end": 1, "text": "x"}])

    def test_instruction_negation_and_unparsed(self):
        from clipops_instruction import parse_instruction
        plan = parse_instruction(
            "do not export, no captions, not vertical, "
            "find strongest 3 moments, add sparkles please")
        ops = [o["op"] for o in plan["operations"]]
        self.assertNotIn("export", ops)
        self.assertNotIn("aspect_ratio", ops)
        self.assertTrue(any(o.get("language") == "none"
                            for o in plan["operations"]))
        self.assertTrue(any("sparkles" in u for u in plan["unparsed"]))

    def test_empty_instruction_not_defaulted(self):
        from clipops_studio_tools import run_tool
        with self.assertRaises(ValueError):
            run_tool("instruction-plan", options={"instruction": ""})


if __name__ == "__main__":
    unittest.main()
