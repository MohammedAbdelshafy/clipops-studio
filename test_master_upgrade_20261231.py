"""Master-upgrade 2026-12-31 regression tests (synthetic fixtures only)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def _cues(texts, step=5.0):
    return [{"start": i * step, "end": (i + 1) * step, "text": t}
            for i, t in enumerate(texts)]


class MomentsExplainableTest(unittest.TestCase):
    def test_arabic_candidates_explainable_and_ranked(self):
        from clipops_moments import propose_clips, rank_clips
        cues = _cues([
            "أهلا بيكم في الحلقة دي هنتكلم عن التسويق.",
            "إزاي تزود مبيعاتك ٣ مرات؟ السر في أول خطوة.",
            "لازم تراجع النتيجة كل أسبوع وتشوف الخطأ فين.",
            "وبعدين بنكمل كلام عادي عن الشغل اليومي والمكتب.",
            "في النهاية شكرا ليكم ونشوفكم الحلقة الجاية.",
        ] * 3)
        result = propose_clips(cues, count=3)
        self.assertTrue(result["clips"])
        clip = result["clips"][0]
        for field in ("rank", "title", "reason", "reasons", "relative_score",
                      "excerpt", "editable", "status", "starts_on_sentence",
                      "ends_on_sentence"):
            self.assertIn(field, clip)
        self.assertEqual(clip["rank"], 1)
        self.assertTrue(0 < clip["relative_score"] <= 1)
        self.assertIsNone(clip["confidence"])  # no fake confidence
        self.assertNotIn("nobody tells you", clip["title"])
        self.assertIn("not a", result["method"])  # no viral prediction
        self.assertTrue(rank_clips(result["clips"], min_confidence=0.5))
        self.assertEqual(rank_clips(result["clips"], status="approved"), [])

    def test_sentence_boundary_preferred(self):
        from clipops_moments import propose_clips
        cues = _cues(["This sentence ends here."] * 8, step=4.0)
        clip = propose_clips(cues, count=1)["clips"][0]
        self.assertTrue(clip["starts_on_sentence"])
        self.assertTrue(clip["ends_on_sentence"])


class ArabicCaptionTest(unittest.TestCase):
    def test_wrap_never_breaks_after_binding_word_or_mid_word(self):
        from clipops_bilingual import check_rtl, wrap_caption, wrap_cues
        text = ("إزاي تعمل كابشن عربي مظبوط في الفيديو من غير ما "
                "الكلام يبوظ أو يتقطع في النص")
        wrapped = wrap_caption(text, max_line=30, max_lines=3)
        lines = wrapped.split("\n")
        self.assertLessEqual(len(lines), 3)
        for line in lines[:-1]:
            self.assertNotIn(line.split()[-1], {"في", "من", "ما", "و"})
        self.assertEqual(" ".join(wrapped.split()), text)  # nothing dropped
        result = wrap_cues([{"start": 0, "end": 4, "text": text}])
        self.assertTrue(result["cues"][0]["rtl"])
        self.assertTrue(check_rtl(result["cues"])["ok"] or
                        result["rtl_check"]["issues"])

    def test_wrap_strips_bidi_controls(self):
        from clipops_bilingual import strip_bidi_controls, wrap_caption
        self.assertEqual(strip_bidi_controls("نص\u200f مخفي"), "نص مخفي")
        self.assertNotIn("\u202e", wrap_caption("abc\u202e def"))

    def test_mixed_arabic_english(self):
        from clipops_bilingual import is_arabic, wrap_caption
        self.assertTrue(is_arabic("هنستخدم ClipOps في المونتاج كل يوم"))
        self.assertIn("ClipOps", wrap_caption(
            "هنستخدم ClipOps في المونتاج كل يوم عشان نوفر وقت كبير"))


class CaptionExportSafetyTest(unittest.TestCase):
    def test_ass_escapes_override_syntax(self):
        from clipops_caption_styles import build_ass
        ass = build_ass([{"start": 0, "end": 2,
                          "text": r"hi {\pos(0,0)} \N bye"}],
                        style="arabic_rtl")
        self.assertIn(r"\{\\pos(0,0)\}", ass)
        self.assertIn("WrapStyle: 2", ass)

    def test_srt_vtt_timestamp_rounding_and_vtt_escape(self):
        from clipops_accessibility import to_srt, to_vtt
        cues = [{"start": 59.9996, "end": 61.0, "text": "a --> <b> & c"}]
        self.assertIn("00:01:00,000 -->", to_srt(cues))
        vtt = to_vtt(cues)
        self.assertIn("00:01:00.000 -->", vtt)
        self.assertNotIn("<b>", vtt)
        self.assertIn("&lt;b&gt;", vtt)


class InstructionPlanTest(unittest.TestCase):
    def test_english_instruction(self):
        from clipops_instruction import parse_instruction
        plan = parse_instruction(
            "Find the strongest 10 moments, create 30-60 second vertical "
            "clips, add Arabic captions, keep the speaker centered, and "
            "export all approved clips")
        ops = {o["op"]: o for o in plan["operations"]}
        self.assertEqual(ops["discover_clips"]["count"], 10)
        self.assertEqual((ops["duration_range"]["min_seconds"],
                          ops["duration_range"]["max_seconds"]), (30, 60))
        self.assertEqual(ops["captions"]["style"], "arabic_rtl")
        self.assertTrue(ops["export"]["approved_only"])
        self.assertFalse(plan["executes"])

    def test_arabic_instruction_and_empty(self):
        from clipops_instruction import parse_instruction
        plan = parse_instruction("طلع أقوى ٥ لحظات رأسي مع ترجمة عربي")
        ops = {o["op"]: o for o in plan["operations"]}
        self.assertEqual(ops["discover_clips"]["count"], 5)
        self.assertEqual(ops["aspect_ratio"]["value"], "9:16")
        with self.assertRaises(ValueError):
            parse_instruction("  ")


class AuditP0FixTest(unittest.TestCase):
    def test_clip_scoped_cues_rebased(self):
        from clipops_studio_tools import _cues
        project = {"segments": [
            {"start": 100, "end": 104, "text": "قبل"},
            {"start": 104, "end": 108, "text": "بعد"}]}
        cues = _cues(project, {"start": 102, "end": 106})
        self.assertEqual([(c["start"], c["end"]) for c in cues],
                         [(0, 2), (2, 4)])

    def test_ass_time_and_karaoke_rtl(self):
        from clipops_caption_styles import _ass_time, build_ass
        self.assertEqual(_ass_time(59.999), "0:01:00.00")
        ass = build_ass([{"start": 5, "end": 7, "text": "ازاي تبدأ؟",
                          "words": [{"text": "ازاي", "start": 5.8, "end": 6.2},
                                    {"text": "تبدأ؟", "start": 6.2, "end": 7}]}],
                        style="karaoke")
        self.assertNotIn(r"{\k", ass)  # RTL shaping preserved

    def test_srt_injection_and_validation(self):
        from clipops_accessibility import to_srt, validate_cues
        srt = to_srt([{"start": 0, "end": 2,
                       "text": "hi\n\n99\n00:00:09,000 --> 00:00:10,000\nfake"}])
        self.assertEqual(srt.count("-->"), 1)
        with self.assertRaises(ValueError):
            validate_cues([{"start": 2, "end": 1, "text": "x"}])

    def test_vowelled_msa_visual_length(self):
        from clipops_bilingual import visual_len, wrap_caption
        text = "السَّلَامُ عَلَيْكُمْ وَرَحْمَةُ اللهِ وَبَرَكَاتُهُ"
        self.assertLess(visual_len(text), len(text))
        self.assertEqual(wrap_caption(text, max_line=42), text)


class SecurityUxFixTest(unittest.TestCase):
    def test_ffmpeg_input_hardening_in_tools(self):
        from clipops_proxy import proxy_command
        cmd = proxy_command("in.mp4", "out.mp4")
        self.assertIn("-protocol_whitelist", cmd)
        self.assertLess(cmd.index("-protocol_whitelist"), cmd.index("-i"))

    def test_encoder_is_public_field(self):
        import studio
        self.assertIn("encoder", studio.PUBLIC_FIELDS)


class SmokeTest(unittest.TestCase):
    def test_stdlib_http_smoke(self):
        sys.path.insert(0, str(Path(__file__).parent / "tools"))
        from smoke_studio_http import run_smoke
        self.assertGreaterEqual(len(run_smoke()), 6)


if __name__ == "__main__":
    unittest.main()
