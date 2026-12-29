"""Real FFmpeg integration and editorial-timing regression tests for pilot presets."""
from dataclasses import replace
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import pilot_edit as edit
from pilot_qc import validate_source
from clipops_caption_qc import MIN_CONTRAST, contrast_ratio


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-filter_threads", "1", "-y",
                    *map(str, args)], check=True, stdout=subprocess.DEVNULL)


class CaptionTests(unittest.TestCase):
    def captions(self, rows, ranges, style="podcast", brand=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profile = edit.STYLES[style]
            cues = edit._caption_files(root, rows, ranges, profile, "shorts", (720, 1280),
                                       edit._brand(brand, profile))
            return cues, (root / "captions.ass").read_text(encoding="utf-8"), (root / "captions.vtt").read_text(encoding="utf-8")

    def test_mixed_script_word_timings_use_safe_phrase_rendering(self):
        rows = [{"start": 10, "end": 12, "text": "ليه RGB مهم؟",
                 "words": [{"start": 10, "end": 10.45, "word": "ليه"},
                           {"start": 10.6, "end": 11, "word": "RGB"},
                           {"start": 11.4, "end": 12, "word": "مهم؟"}]}]
        cues, ass, vtt = self.captions(rows, [(10.3, 11.9)])
        self.assertEqual([c["timing"] for c in cues], ["phrase"])
        self.assertEqual(cues[0]["animation_fallback"], "rtl-shaping")
        self.assertEqual((cues[0]["start"], cues[0]["end"]), (0, 1.6))
        self.assertEqual(ass.count("Dialogue:"), 1)
        self.assertNotIn(r"{\1c", ass)
        self.assertIn("00:00:00.000 --> 00:00:01.600", vtt)
        self.assertIn(rows[0]["text"], vtt)
        self.assertLessEqual(max(cues[0]["line_widths"]), cues[0]["max_width"])

    def test_speaker_palette_creates_safe_per_speaker_ass_styles(self):
        rows = [
            {"start": 0, "end": .8, "text": "Hello there", "speaker": "Host"},
            {"start": 1, "end": 1.8, "text": "Welcome back", "speaker": "Guest"},
        ]
        cues, ass, _ = self.captions(rows, [(0, 2)], brand={
            "speaker_colors": {"Host": "#56B4E9", "Guest": "#E69F00"}
        })
        self.assertEqual([cue["speaker"] for cue in cues], ["Host", "Guest"])
        self.assertIn("Style: Speaker01,", ass)
        self.assertIn("Style: Speaker02,", ass)
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:00.80,Speaker01,", ass)
        self.assertIn("Dialogue: 0,0:00:01.00,0:00:01.80,Speaker02,", ass)
        self.assertNotIn("Host,Welcome", ass)
        style_records = [line for line in ass.splitlines() if line.startswith("Style: ")]
        self.assertEqual(len(style_records), 3)
        self.assertTrue(all(len(line.split(",")) == 23 for line in style_records), style_records)

    def test_speaker_palette_defaults_are_distinct_and_contrast_safe(self):
        app = (Path(__file__).parent / "studio" / "app.js").read_text(encoding="utf-8")
        match = re.search(r"const speakerDefaults = \[(.*?)\];", app, flags=re.S)
        self.assertIsNotNone(match, "Desktop settings must define its speaker palette")
        colors = re.findall(r"'(#[0-9A-Fa-f]{6})'", match.group(1))
        self.assertEqual(len(colors), 16)
        self.assertEqual(len(set(colors)), 16)
        for color in colors:
            for style in edit.STYLES.values():
                self.assertGreaterEqual(
                    contrast_ratio(color, style.background), MIN_CONTRAST,
                    f"{color} is not legible against the {style.name if hasattr(style, 'name') else style} caption panel"
                )

    def test_overlapping_speakers_fall_back_to_neutral_caption_style(self):
        rows = [
            {"start": 0, "end": 1.2, "text": "First voice", "speaker": "Host"},
            {"start": .8, "end": 1.7, "text": "Second voice", "speaker": "Guest"},
        ]
        cues, ass, _ = self.captions(rows, [(0, 2)], brand={
            "speaker_colors": {"Host": "#56B4E9", "Guest": "#E69F00"}
        })
        self.assertEqual(len(cues), 1)
        self.assertNotIn("speaker", cues[0])
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:01.70,Body,", ass)

    def test_left_to_right_words_still_highlight_at_their_real_times(self):
        rows = [{"start": 10, "end": 12, "text": "Why RGB matters?",
                 "words": [{"start": 10, "end": 10.45, "word": "Why"},
                           {"start": 10.6, "end": 11, "word": "RGB"},
                           {"start": 11.4, "end": 12, "word": "matters?"}]}]
        cues, ass, _ = self.captions(rows, [(10.3, 11.9)])
        self.assertEqual(cues[0]["timing"], "word-highlight")
        self.assertNotIn("animation_fallback", cues[0])
        self.assertIn("0:00:00.30,0:00:00.70", ass)
        self.assertIn(r"{\1c", ass)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg toolchain required")
    def test_rtl_render_matches_a_single_shaped_line(self):
        # Compare decoded pixels, not only generated ASS strings: colour tags in
        # otherwise valid ASS have actually reordered Arabic runs in libass.
        with tempfile.TemporaryDirectory() as tmp:
            profile = edit.STYLES["egyptian"]
            for phrase in ("إزاي تختار الألوان الصح", "ليه RGB مهم؟"):
                words = phrase.split()
                rows = [{"start": 0, "end": len(words) * .5, "text": phrase,
                         "words": [{"start": i * .5, "end": (i + 1) * .5, "word": word}
                                   for i, word in enumerate(words)]}]
                frames = []
                for name, style in (("requested", profile), ("reference", replace(profile, highlight=False))):
                    directory = Path(tmp) / name
                    directory.mkdir(exist_ok=True)
                    edit._caption_files(directory, rows, [(0, len(words) * .5)], style, "reels",
                                        (480, 720), edit._brand(None, style))
                    proc = subprocess.run(
                        ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                         "color=c=black:s=480x720:r=2:d=3", "-vf",
                         r"ass=filename=captions.ass:shaping=complex,select=eq(n\,1)",
                         "-frames:v", "1", "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-threads", "1",
                         "-f", "rawvideo", "pipe:1"], cwd=directory, check=True, capture_output=True)
                    frames.append(proc.stdout)
                with self.subTest(phrase=phrase):
                    self.assertGreater(len(set(frames[0])), 1, "caption frame was blank")
                    self.assertEqual(frames[0], frames[1])

    def test_caption_edit_discards_stale_word_animation_and_escapes_markup(self):
        rows = [{"start": 2, "end": 3, "text": "Edited <b> a {tag}",
                 "words": [{"start": 2, "end": 3, "word": "Original"}]}]
        cues, ass, vtt = self.captions(rows, [(1, 3)])
        self.assertEqual(cues[0]["timing"], "phrase")
        self.assertIn("&lt;b&gt;", vtt)
        self.assertIn(r"\{tag\}", ass)
        self.assertNotIn("Original", ass)
        self.assertEqual(ass.count("Dialogue:"), 1)

    def test_reviewed_removal_remaps_sidecars_and_does_not_fill_silence(self):
        rows = [{"start": 2, "end": 3, "text": "Keep this."}, {"start": 5, "end": 6, "text": "Next phrase."}]
        cues, _, _ = self.captions(rows, [(1, 3.25), (4.75, 8)])
        self.assertEqual([(c["start"], c["end"]) for c in cues], [(1, 2), (2.5, 3.5)])
        trims = edit.suggest_trims(rows, 1, 8)
        self.assertEqual((trims[0]["start"], trims[0]["end"]), (3.25, 4.75))
        with self.assertRaises(ValueError):
            edit._keep_ranges(1, 8, [(2, 5), (4, 6)])

    def test_caption_overflow_refuses_unreadable_text(self):
        with self.assertRaisesRegex(ValueError, "safe area"):
            self.captions([{"start": 0, "end": 2, "text": "x" * 512}], [(0, 2)])

    def test_safe_speaker_fallback_and_crosstalk(self):
        rows = [{"start": 0, "end": 2, "speaker": "guest"}, {"start": 1, "end": 3, "speaker": "host"}]
        self.assertEqual(edit._speaker_points(rows, 0, 3, {"host": .2, "guest": .8}), [])
        self.assertEqual(edit._speaker_points(rows, 0, 3, {}), [])
        with self.assertRaises(ValueError):
            edit._anchors({"guest": float("nan")})
        with self.assertRaises(ValueError):
            edit._brand({"logo": "any.png"}, edit.STYLES["fashion"])
        with self.assertRaisesRegex(ValueError, "Speaker colors"):
            edit._brand({"speaker_colors": {"Host": "not-a-color"}}, edit.STYLES["fashion"])
        with self.assertRaisesRegex(ValueError, "contrast"):
            edit._brand({"speaker_colors": {"Host": "#171B25"}}, edit.STYLES["podcast"])
        self.assertGreaterEqual(
            __import__("clipops_caption_qc").contrast_ratio("#F0D36C", edit.STYLES["egyptian"].background),
            4.5)
        with self.assertRaisesRegex(ValueError, "sixteen"):
            edit._brand({"speaker_colors": {f"Speaker{i}": "#FFFFFF" for i in range(17)}},
                        edit.STYLES["fashion"])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg toolchain required")
class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.source = cls.root / "test.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=12", "-f", "lavfi", "-i",
               "sine=frequency=432:sample_rate=48000", "-t", "3", "-c:v", "libx264",
               "-threads", "1", "-pix_fmt", "yuv420p", "-c:a", "aac", cls.source)
        cls.rows = [{"start": 0, "end": .75, "text": "Warm light", "speaker": "A"},
                    {"start": 1.2, "end": 2.8, "text": "شكل الضوء", "speaker": "B"}]

    def test_cutaway_logo_two_person_crop_cleanup_and_sidecars(self):
        from PIL import Image
        logo = self.root / "logo.png"
        Image.new("RGBA", (60, 30), (225, 65, 138, 180)).save(logo)
        result = edit.render(self.source, self.root / "layout.mp4", .25, 2.5, self.rows,
                             "egyptian", "reels", resolution=720, framing="split",
                             speaker_positions={"A": .23, "B": .75}, cleanup=True, push_in=True,
                             remove_ranges=[(.85, 1.1)],
                             cutaways=[{"path": self.source, "at": .3, "until": .75, "rights_confirmed": True}],
                             brand={"logo": logo, "rights_confirmed": True})
        info = validate_source(result["file"])
        self.assertEqual(info["dimensions"], [720, 1280])
        self.assertEqual(result["expected_duration"], 2)
        self.assertAlmostEqual(info["duration"], 2, delta=.09)
        self.assertEqual(result["framing"], "split")
        self.assertEqual(result["cutaway_count"], 1)
        self.assertTrue(info["has_audio"])
        text = Path(result["srt"]).read_text(encoding="utf-8")
        self.assertIn("00:00:00,700 --> 00:00:02,000", text)
        self.assertIn("شكل الضوء", text)

    def test_render_reports_rtl_fallback_without_disabling_english_highlights(self):
        rows = [{"start": .1, "end": .9, "text": "إزاي تختار",
                 "words": [{"start": .1, "end": .45, "word": "إزاي"},
                           {"start": .5, "end": .9, "word": "تختار"}]},
                {"start": 1.6, "end": 2.5, "text": "choose colors",
                 "words": [{"start": 1.6, "end": 2, "word": "choose"},
                           {"start": 2.1, "end": 2.5, "word": "colors"}]}]
        rendered = edit.render(self.source, self.root / "rtl.mp4", 0, 2.7, rows,
                               "egyptian", "reels", resolution=720, encoder="cpu")
        self.assertEqual(rendered["caption_mode"], ["phrase", "word-highlight"])
        self.assertTrue(any("right-to-left" in warning for warning in rendered["warnings"]))
        self.assertIn("إزاي تختار", Path(rendered["srt"]).read_text(encoding="utf-8"))

    def test_rejected_4k_and_unlicensed_asset_leave_no_output(self):
        out = self.root / "bad.mp4"
        with self.assertRaisesRegex(ValueError, "4K"):
            edit.render(self.source, out, 0, 1, self.rows, resolution=2160)
        with self.assertRaisesRegex(ValueError, "rights"):
            edit.render(self.source, out, 0, 1, self.rows, resolution=720,
                        cutaways=[{"at": 0, "until": .5, "path": self.source}])
        self.assertFalse(out.exists())
        self.assertFalse(out.with_suffix(".vtt").exists())
        self.assertFalse(list(self.root.glob(".clipops-render-*")))

    def test_fractional_jump_cut_and_local_accent_pass_full_decode(self):
        from pilot_qc import inspect_export
        accent = self.root / "cue.wav"
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000", "-t", "0.18", accent)
        out = self.root / "edit-clock.mp4"
        result = edit.render(self.source, out, .11, 2.73, self.rows, resolution=720, encoder="cpu",
                             remove_ranges=[(.83, 1.13)],
                             sound_accents=[{"path": accent, "at": .28, "rights_confirmed": True}],
                             music={"path": accent, "gain_db": -27, "rights_confirmed": True})
        self.assertEqual(result["sound_accent_count"], 1)
        self.assertTrue(result["music_ducking"])
        quality = inspect_export(out, result["expected_duration"], result["dimensions"], result["captions"],
                                 source_info=validate_source(self.source), require_sidecars=True)
        self.assertTrue(quality["passed"], quality)

    def test_timed_punch_in_maps_through_a_reviewed_cut(self):
        from pilot_qc import inspect_export
        target = self.root / "punch.mp4"
        rendered = edit.render(self.source, target, 0, 2.7, self.rows, resolution=720,
                               remove_ranges=[(.8,1.15)],
                               punch_ins=[{"start":1.35,"end":2.25,"scale":1.08}])
        (start, end, scale), = rendered["punch_ins"]
        self.assertAlmostEqual(start, 1.0)
        self.assertAlmostEqual(end, 1.9)
        self.assertEqual(scale, 1.08)
        qc = inspect_export(target, rendered["expected_duration"], rendered["dimensions"],
                            rendered["captions"], source_info=validate_source(self.source))
        self.assertTrue(qc["passed"], qc)
        with self.assertRaisesRegex(ValueError, "retained source"):
            edit.punch_in_plan([{"start":.5,"end":1.4,"scale":1.08}], [(0,.8),(1.15,2.7)])

    def test_uhd_supported_source_exports_landscape_at_native_resolution(self):
        src = self.root / "uhd.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=3840x2160:r=8", "-t", "0.375",
               "-frames:v", "3", "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast",
               "-pix_fmt", "yuv420p", src)
        out = self.root / "native.mp4"
        result = edit.render(src, out, 0, .375, [], "minimal", "landscape", resolution=2160)
        self.assertEqual(validate_source(out)["dimensions"], [3840, 2160])
        self.assertFalse(result["upscaled"])

    def test_interrupted_render_preserves_existing_output_and_sidecars(self):
        out = self.root / "preserved.mp4"
        out.write_bytes(b"previous")
        out.with_suffix(".srt").write_text("previous")
        with patch.object(edit, "_local_run", side_effect=RuntimeError("cancelled ffmpeg")):
            with self.assertRaisesRegex(RuntimeError, "cancelled"):
                edit.render(self.source, out, 0, 1, [], resolution=720)
        self.assertEqual(out.read_bytes(), b"previous")
        self.assertEqual(out.with_suffix(".srt").read_text(), "previous")
        self.assertFalse(list(self.root.glob(".clipops-render-*")))


if __name__ == "__main__":
    unittest.main()
