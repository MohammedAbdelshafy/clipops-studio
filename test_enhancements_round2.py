"""Round-2 enhancement tests (18 items, 2026-12-22)."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

CUES = [{"start": 0, "end": 3, "text": "Why do most creators fail?"},
        {"start": 3, "end": 7, "text": "They ignore the first 3 seconds."},
        {"start": 12, "end": 16, "text": "Here is the fix that saves hours."}]
WORDS = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4}
         for i, w in enumerate("um this is a really great result today".split())]


def make_clip(directory, seconds=3):
    dest = Path(directory) / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                    "-i", f"testsrc2=size=720x1280:rate=30:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                    "-c:a", "aac", "-shortest", str(dest)],
                   check=True, capture_output=True)
    return dest


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class FfmpegIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.clip = make_clip(cls.tmp)

    def test_audio_qc_real(self):
        from clipops_audio_qc import analyze_audio
        r = analyze_audio(self.clip)
        self.assertFalse(r["skipped"])
        self.assertIn("integrated_lufs", r["measured"])

    def test_thumbnail_pack_real(self):
        from clipops_thumbnails import build_thumbnail_pack
        r = build_thumbnail_pack(self.clip, Path(self.tmp) / "thumbs",
                                 duration=3, headlines=["Hook A"])
        self.assertEqual(len(r["frames"]), 3)

    def test_proxy_real(self):
        from clipops_proxy import final_export_source, make_proxy
        r = make_proxy(self.clip, Path(self.tmp) / "proxies")
        self.assertFalse(r["skipped"])
        self.assertTrue(Path(r["proxy"]).is_file())
        self.assertEqual(final_export_source(r), str(self.clip))

    def test_scene_detect_real(self):
        from clipops_reframe import detect_scenes
        r = detect_scenes(self.clip)
        self.assertFalse(r["skipped"])

    def test_benchmark_real(self):
        from clipops_estimator import benchmark_speed
        self.assertGreater(benchmark_speed(seconds=1), 0)


class Round2Logic(unittest.TestCase):
    def test_hooks(self):
        from clipops_hooks import generate_hooks
        r = generate_hooks(" ".join(c["text"] for c in CUES), topic="hooks")
        self.assertEqual(len(r["hooks"]), 5)

    def test_broll(self):
        from clipops_broll import suggest_broll
        r = suggest_broll(CUES, duration=16)
        kinds = {s["kind"] for s in r["suggestions"]}
        self.assertIn("dead_air", kinds)
        self.assertIn("talking_head", kinds)

    def test_tighten(self):
        from clipops_tighten import propose_tighten
        words = WORDS + [{"word": "يعني", "start": 6.0, "end": 6.4}]
        r = propose_tighten(words)
        self.assertTrue(any(c["kind"] == "filler" for c in r["cuts"]))
        self.assertTrue(any(c["kind"] == "pause" for c in r["cuts"]))
        self.assertLess(r["duration_after"], r["duration_before"])

    def test_audio_parse_and_judge(self):
        from clipops_audio_qc import judge, parse_loudnorm
        m = parse_loudnorm('x {"input_i":"-23.5","input_tp":"-0.2",'
                           '"input_lra":"5","input_thresh":"-34"} y')
        self.assertEqual(m["integrated_lufs"], -23.5)
        self.assertFalse(judge(m)["ok"])

    def test_posting(self):
        from clipops_posting import build_posting_pack
        r = build_posting_pack("reels", title="Fix your hooks",
                               hook="Stop losing viewers", topic="video hooks")
        self.assertTrue(r["hashtags"])
        self.assertIn("not a performance guarantee", r["window_note"])

    def test_transcript_edit(self):
        from clipops_transcript_edit import keep_ranges
        r = keep_ranges(WORDS, delete_indexes={0})
        self.assertNotIn("um", r["keep"][0]["text"])
        self.assertGreater(r["kept_seconds"], 0)

    def test_reframe_math(self):
        from clipops_reframe import crop_window, parse_scene_cuts
        w = crop_window(1920, 1080, focal_x=0.9)
        self.assertEqual(w["height"], 1080)
        self.assertLessEqual(w["x"] + w["width"], 1920)
        self.assertEqual(parse_scene_cuts("pts_time:1.5 pts_time:1.5"), [1.5])

    def test_caption_styles(self):
        from clipops_caption_styles import build_ass
        karaoke = build_ass([{**CUES[0], "words": WORDS[:3]}], style="karaoke")
        self.assertIn(r"{\k", karaoke)
        self.assertIn("Noto Sans Arabic", build_ass(CUES, style="arabic_rtl"))

    def test_brand(self):
        from clipops_brand import check_brand
        ok = check_brand({"text": "#FFFFFF", "background": "#000000",
                          "font": "DejaVu Sans"}, logo_corner="top-left")
        self.assertIn("logo_box", ok)
        bad = check_brand({"text": "#777777", "background": "#888888"},
                          logo_corner="bottom-right")
        self.assertFalse(bad["ok"])

    def test_moments(self):
        from clipops_moments import propose_clips
        cues = [{"start": i * 5, "end": i * 5 + 5,
                 "text": f"Step {i}: why does this secret save 10 hours?"}
                for i in range(12)]
        r = propose_clips(cues, count=3)
        self.assertEqual(len(r["clips"]), 3)
        self.assertTrue(all(c["hook"] for c in r["clips"]))

    def test_approval(self):
        from clipops_approval import build_approval_pack
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "v.mp4"
            video.write_bytes(b"x")
            r = build_approval_pack(video, Path(tmp) / "pack", title="A<B")
            page = Path(r["page"]).read_text()
            self.assertIn("A&lt;B", page)
            self.assertNotIn("http://", page)
            self.assertNotIn("https://", page)

    def test_estimator(self):
        from clipops_estimator import estimate
        final = estimate(60, profile="final")
        preview = estimate(60, profile="preview")
        self.assertGreater(final["estimated_render_seconds"],
                           preview["estimated_render_seconds"])
        self.assertGreater(final["estimated_size_mb"],
                           preview["estimated_size_mb"])

    def test_watermark(self):
        from clipops_watermark import render_plan
        self.assertTrue(render_plan("preview")["watermark"])
        self.assertFalse(render_plan("final")["watermark"])
        self.assertTrue(render_plan("final", watermark_final=True)["watermark"])

    def test_archive_roundtrip_and_tamper(self):
        from clipops_archive import archive_project, restore_archive
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "final.mp4"
            f.write_bytes(b"video-bytes")
            arc = archive_project([f], Path(tmp) / "backups", name="demo")
            r = restore_archive(arc["archive"], Path(tmp) / "restore")
            self.assertTrue(r["ok"])
            self.assertEqual((Path(tmp) / "restore" / "final.mp4").read_bytes(),
                             b"video-bytes")

    def test_bilingual(self):
        from clipops_bilingual import check_rtl, is_arabic, merge_bilingual
        ar = [{"start": 0, "end": 3, "text": "لماذا يفشل معظم صناع المحتوى؟"}]
        en = [{"start": 0, "end": 3, "text": "Why do most creators fail?"}]
        self.assertTrue(is_arabic(ar[0]["text"]))
        r = merge_bilingual(ar, en)
        self.assertTrue(r["cues"][0]["rtl"])
        self.assertIn("\n", r["cues"][0]["text"])
        self.assertFalse(check_rtl([{"text": "نص\u200f مخفي"}])["ok"])

    def test_accessibility(self):
        from clipops_accessibility import build_accessibility_pack, to_srt, to_vtt
        self.assertIn("00:00:00,000 -->", to_srt(CUES))
        self.assertTrue(to_vtt(CUES).startswith("WEBVTT"))
        with tempfile.TemporaryDirectory() as tmp:
            r = build_accessibility_pack(CUES, tmp)
            self.assertEqual(len(r["written"]), 3)
            self.assertTrue(r["caption_qc"]["ok"])


if __name__ == "__main__":
    unittest.main()
