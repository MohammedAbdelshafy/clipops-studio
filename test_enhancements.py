"""Tests for the 2026-12-22 enhancement modules (1-12 + extras)."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import clipops_autosave
import clipops_cache
import clipops_caption_qc as qc
import clipops_config
import clipops_delivery_pack as pack
import clipops_fonts
import clipops_health
import clipops_presets
import clipops_queue
import clipops_templates
import clipops_update


class Fonts(unittest.TestCase):
    def test_fallback_is_explicit(self):
        result = clipops_fonts.resolve_font(
            "DejaVu Sans", exists=lambda p: p == "/System/Library/Fonts/Helvetica.ttc")
        self.assertTrue(result["fallback"])
        self.assertEqual(result["requested"], "DejaVu Sans")

    def test_windows_system_font_is_an_explicit_fallback(self):
        def windows_arial(path):
            normalized = str(path).lower().replace("\\", "/")
            return normalized.endswith("/fonts/arialbd.ttf")
        result = clipops_fonts.resolve_font("DejaVu Sans", exists=windows_arial)
        self.assertTrue(result["fallback"])
        self.assertTrue(result["path"].lower().endswith("arialbd.ttf"))
        self.assertEqual(result["requested"], "DejaVu Sans")

    def test_windows_unicode_font_can_fallback_for_arabic(self):
        def windows_arabic(path):
            normalized = str(path).lower().replace("\\", "/")
            return normalized.endswith("/fonts/arialuni.ttf")
        result = clipops_fonts.resolve_font("Noto Sans Arabic", exists=windows_arabic)
        self.assertTrue(result["fallback"])
        self.assertTrue(result["path"].lower().endswith("arialuni.ttf"))

    def test_missing_font_raises(self):
        with self.assertRaises(RuntimeError):
            clipops_fonts.resolve_font("DejaVu Sans", exists=lambda p: False)


class Health(unittest.TestCase):
    def test_report_shape_and_speed(self):
        report = clipops_health.health_check(port=18765)
        self.assertIn("checks", report)
        self.assertLess(report["seconds"], 5)
        self.assertIn("python", clipops_health.format_report(report))

    def test_port_health_recognizes_running_clipops_instance(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"<!doctype html><title>ClipOps Studio</title>"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self.assertEqual(
                clipops_health._port_health(server.server_port),
                (True, "ClipOps Studio already running on this port"),
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_port_health_rejects_unrelated_listener(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"another local service"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self.assertEqual(
                clipops_health._port_health(server.server_port),
                (False, "already in use by another service"),
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


class Presets(unittest.TestCase):
    def test_all_presets_final_vs_preview(self):
        for name in clipops_presets.PRESETS:
            args, report = clipops_presets.ffmpeg_args(name, "final")
            self.assertIn("loudnorm", " ".join(args))
            self.assertEqual(report["profile"], "final")
            _, preview = clipops_presets.ffmpeg_args(name, "preview")
            self.assertIn("SPEED-FIRST", preview["quality_note"])

    def test_dimensions_and_stream_copy(self):
        self.assertEqual((clipops_presets.get_preset("reels").width,
                          clipops_presets.get_preset("reels").height), (1080, 1920))
        self.assertTrue(clipops_presets.stream_copy_safe(1080, 1920, 30, "reels"))
        self.assertFalse(clipops_presets.stream_copy_safe(720, 1280, 30, "reels"))

    def test_unknown_preset_and_videotoolbox(self):
        with self.assertRaises(ValueError):
            clipops_presets.get_preset("nope")
        args, _ = clipops_presets.ffmpeg_args("reels", encoder="videotoolbox")
        self.assertIn("h264_videotoolbox", args)


class CaptionQC(unittest.TestCase):
    def test_flags_long_fast_and_contrast(self):
        cues = [{"start": 0, "end": 1, "text": "x" * 60},
                {"start": 2, "end": 5, "text": "short and calm"}]
        report = qc.check_captions(cues, text_color="#777777",
                                   background_color="#888888")
        kinds = {i["kind"] for i in report["issues"]}
        self.assertIn("line_too_long", kinds)
        self.assertIn("too_fast", kinds)
        self.assertIn("low_contrast", kinds)
        self.assertFalse(report["ok"])

    def test_clean_captions_pass_and_safe_area(self):
        preset = clipops_presets.get_preset("reels")
        ok = qc.check_captions([{"start": 0, "end": 3, "text": "hello world"}],
                               preset=preset, text_color="#FFFFFF",
                               background_color="#000000")
        self.assertTrue(ok["ok"])
        bad = qc.check_captions(
            [{"start": 0, "end": 3, "text": "hi", "x": 0.0, "y": 0.9, "w": 0.5, "h": 0.05}],
            preset=preset)
        self.assertIn("safe_area_bottom", {i["kind"] for i in bad["issues"]})


class Queue(unittest.TestCase):
    def test_resume_retry_skip_done_parallel(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            queue = clipops_queue.BatchQueue(path, workers=99)
            self.assertEqual(queue.workers, clipops_queue.MAX_WORKERS)
            queue.add("a", {"n": 1}); queue.add("b", {"n": 2}); queue.add("c", {"n": 3})
            def handler(payload):
                if payload["n"] == 2:
                    raise RuntimeError("boom")
            result = queue.run(handler)
            self.assertEqual((result["done"], result["failed"]), (2, 1))
            # Reload = resume; done jobs are skipped, failed retried only.
            queue2 = clipops_queue.BatchQueue(path)
            self.assertEqual(queue2.retry_failed(), 1)
            result2 = queue2.run(lambda p: None)
            self.assertEqual(result2["ran"], 1)
            queue2.pause()
            queue2.add("d", {})
            self.assertEqual(queue2.run(lambda p: None)["paused_skipped"], 1)


class Templates(unittest.TestCase):
    def test_roundtrip_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = clipops_templates.save_template(tmp, {
                "name": "Acme Dental", "preset": "reels", "profile": "final",
                "accent": "#8EE3C6", "font": "DejaVu Sans"})
            loaded = clipops_templates.load_template(path)
            self.assertEqual(loaded["name"], "Acme Dental")
            self.assertEqual(len(clipops_templates.list_templates(tmp)), 1)
            with self.assertRaises(ValueError):
                clipops_templates.validate_template({"name": "x", "bogus": 1})
            with self.assertRaises(ValueError):
                clipops_templates.validate_template({"name": "x", "accent": "red"})


class DeliveryPack(unittest.TestCase):
    def test_pack_and_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "clip.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi",
                            "-i", "color=s=320x568:r=30", "-t", "1",
                            "-c:v", "libx264", str(video)], check=True)
            dry = pack.build_pack([video], Path(tmp) / "out", dry_run=True)
            self.assertEqual(dry["written"], [])
            result = pack.build_pack([video], Path(tmp) / "out",
                                     caption_text="hello", hashtags=["clipops"])
            self.assertIn("clip.mp4", result["written"])
            self.assertIn("caption.txt", result["written"])
            self.assertTrue(Path(result["zip_path"]).is_file())


class CacheAutosaveUpdateConfig(unittest.TestCase):
    def test_cache_hit_skips_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.txt"; src.write_text("data")
            out = Path(tmp) / "out.mp4"
            cache = clipops_cache.RenderCache(Path(tmp) / "cache")
            calls = []
            def render(path):
                calls.append(1); path.write_bytes(b"video")
            _, hit1, _ = cache.get_or_render([src], {"crf": 18}, out, render)
            _, hit2, _ = cache.get_or_render([src], {"crf": 18}, out, render)
            self.assertEqual((hit1, hit2, len(calls)), (False, True, 1))

    def test_autosave_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            saver = clipops_autosave.Autosaver(tmp, interval_seconds=1)
            saver.save_now({"timeline": [1, 2]})
            candidate = saver.recovery_candidate(newer_than=0)
            self.assertEqual(candidate["state"]["timeline"], [1, 2])
            self.assertIsNone(saver.recovery_candidate(newer_than=10**12))
            saver.clear()
            self.assertIsNone(saver.recovery_candidate())

    def test_update_report_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", "-b", "main", tmp], check=True)
            subprocess.run(["git", "-C", tmp, "config", "user.email", "t@t"], check=True)
            subprocess.run(["git", "-C", tmp, "config", "user.name", "t"], check=True)
            Path(tmp, "f").write_text("x")
            subprocess.run(["git", "-C", tmp, "add", "."], check=True)
            subprocess.run(["git", "-C", tmp, "commit", "-qm", "init"], check=True)
            subprocess.run(["git", "-C", tmp, "remote", "add", "origin", tmp], check=True)
            report = clipops_update.check_update(tmp, branch="main")
            self.assertFalse(report["update_available"])
            self.assertEqual(report["action_taken"], "none (report only)")

    def test_config_precedence_and_unknown_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clipops.json"
            path.write_text(json.dumps({"preset": "square", "queue_workers": 99}))
            config = clipops_config.load_config(path, env={"CLIPOPS_PROFILE": "preview"})
            self.assertEqual(config["preset"], "square")
            self.assertEqual(config["profile"], "preview")
            self.assertEqual(config["queue_workers"], 4)
            path.write_text(json.dumps({"nope": 1}))
            with self.assertRaises(ValueError):
                clipops_config.load_config(path, env={})


class EncoderIntegration(unittest.TestCase):
    def test_videotoolbox_registered_cpu_default_unchanged(self):
        import pilot_edit
        self.assertIn("videotoolbox", pilot_edit.ENCODERS)
        args, name, _ = pilot_edit._select_encoder("auto")
        self.assertEqual(name, "libx264")  # default contract unchanged


if __name__ == "__main__":
    unittest.main()
