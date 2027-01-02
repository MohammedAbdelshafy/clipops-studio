"""Regression tests for the 2027-01-02 ClipOps audit and Purple 3D upgrade."""
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import zipfile

import clipops_archive
import clipops_health
import clipops_social
import clipops_studio_tools as studio_tools
from studio import DeskServer


class AuditSecurityAndReliabilityTests(unittest.TestCase):
    def test_friendly_error_scrubs_windows_and_unc_paths(self):
        err = RuntimeError(
            r"Failed reading C:\Users\Jane Doe\My Videos\secret.mp4 "
            r"and \\nas-server\Client Share\raw_take.mov "
            r"and \\?\C:\Long Path\clip.mov "
            r"and C:/Users/abdel/projects/clip.mp4"
        )
        payload = studio_tools.friendly_error(err)
        for leak in (r"C:\Users", "Jane Doe", r"\\nas-server", "Client Share", r"\\?\\", "C:/Users"):
            self.assertNotIn(leak, payload["what_happened"])
        self.assertIn("[local file]", payload["what_happened"])
        ff = studio_tools.friendly_error(RuntimeError(r"C:\tools\ffmpeg.exe missing"))
        self.assertNotIn(r"C:\tools", ff["what_happened"])
        self.assertIn("Windows", ff["what_to_do"])

    def test_health_and_error_fixes_include_windows_guidance(self):
        ffmpeg_payload = studio_tools.friendly_error(RuntimeError("ffmpeg missing"))
        self.assertIn("Windows", ffmpeg_payload["what_to_do"])
        with patch("clipops_health.shutil.which", return_value=None):
            report = clipops_health.health_check(port=0)
        ffmpeg_check = next(c for c in report["checks"] if c["name"] == "ffmpeg")
        self.assertIn("Windows", ffmpeg_check["fix"])
        py_check = next(c for c in report["checks"] if c["name"] == "python")
        self.assertIn("Windows", py_check["fix"])

    def test_restore_archive_blocks_oversized_and_count_bomb_before_extract(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            # 1) Too many files in archive
            many_zip = base / "many.zip"
            max_files = getattr(clipops_archive, "MAX_ARCHIVE_FILES", 500)
            with zipfile.ZipFile(many_zip, "w") as zf:
                zf.writestr("manifest.json", json.dumps({"name": "bomb", "files": {}}))
                for i in range(max_files + 1):
                    zf.writestr(f"f{i}.txt", b"x")
            with self.assertRaises(ValueError):
                clipops_archive.restore_archive(many_zip, base / "out_many")

            # 2) ZipInfo.file_size disagrees with manifest metadata
            mismatch_zip = base / "mismatch.zip"
            with zipfile.ZipFile(mismatch_zip, "w") as zf:
                zf.writestr("note.txt", b"abcdef")
                zf.writestr(
                    "manifest.json",
                    json.dumps({
                        "name": "mismatch",
                        "files": {"note.txt": {"sha256": "0" * 64, "bytes": 2}},
                    }),
                )
            with self.assertRaises(ValueError):
                clipops_archive.restore_archive(mismatch_zip, base / "out_mismatch")

            # 3) Single member exceeds MAX_ARCHIVE_MEMBER_BYTES
            big_zip = base / "big.zip"
            with zipfile.ZipFile(big_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("a.bin", b"hello")
                zf.writestr(
                    "manifest.json",
                    json.dumps({
                        "name": "big",
                        "files": {"a.bin": {"sha256": "0" * 64, "bytes": 5}},
                    }),
                )
            with patch.object(clipops_archive, "MAX_ARCHIVE_MEMBER_BYTES", 4, create=True):
                with self.assertRaises(ValueError):
                    clipops_archive.restore_archive(big_zip, base / "out_big")

            # 4) Oversized manifest.json blocked while streaming even if header size is small
            manifest_zip = base / "big_manifest.zip"
            with zipfile.ZipFile(manifest_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("manifest.json", json.dumps({"name": "m", "files": {}, "pad": "x" * 2048}))
            with patch.object(clipops_archive, "MAX_MANIFEST_BYTES", 256, create=True):
                with self.assertRaises(ValueError):
                    clipops_archive.restore_archive(manifest_zip, base / "out_manifest")

            # 5) Duplicate member names rejected
            dup_zip = base / "dup.zip"
            with zipfile.ZipFile(dup_zip, "w") as zf:
                zf.writestr("a.txt", b"1")
                zf.writestr("a.txt", b"2")
                zf.writestr("manifest.json", json.dumps({"name": "dup", "files": {}}))
            with self.assertRaises(ValueError):
                clipops_archive.restore_archive(dup_zip, base / "out_dup")

            # 6) Boolean bytes metadata rejected
            bool_zip = base / "bool.zip"
            with zipfile.ZipFile(bool_zip, "w") as zf:
                zf.writestr("b.txt", b"x")
                zf.writestr(
                    "manifest.json",
                    json.dumps({"name": "b", "files": {"b.txt": {"sha256": "0" * 64, "bytes": True}}}),
                )
            with self.assertRaises(ValueError):
                clipops_archive.restore_archive(bool_zip, base / "out_bool")

    def test_archive_store_atomic_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = studio_tools.ArchiveStore(root)
            pid = "a" * 32
            with patch.object(Path, "write_text", side_effect=AssertionError("must use atomic temp+replace")):
                saved = store.set_archived(pid, True)
            self.assertEqual(saved, [pid])
            self.assertEqual(store.archived_ids(), {pid})
            self.assertEqual(list(root.glob("*.tmp")), [])

    def test_mutating_project_tools_return_409_when_project_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pid = "c" * 32
            (root / pid).mkdir()
            engine = Mock()
            engine.get_project.return_value = {
                "id": pid,
                "name": "Active job project",
                "source": {"name": "clip.mp4", "duration": 10},
                "status": "processing",
                "segments": [],
                "candidates": [],
            }
            with DeskServer(0, root, engine) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    def req(method, path, body=None, **headers):
                        conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                        try:
                            conn.request(method, path, body=body, headers=headers)
                            res = conn.getresponse()
                            return res.status, dict(res.getheaders()), res.read()
                        finally:
                            conn.close()

                    _, hdrs, _ = req("GET", "/")
                    cookie = SimpleCookie(hdrs["Set-Cookie"])
                    auth = {"Cookie": "; ".join(f"{k}={v.value}" for k, v in cookie.items())}
                    _, _, sess = req("GET", "/api/session", **auth)
                    headers = {
                        **auth,
                        "Origin": f"http://127.0.0.1:{server.server_port}",
                        "X-ClipOps-CSRF": json.loads(sess)["csrf"],
                        "Content-Type": "application/json",
                    }
                    with server.lock:
                        server.active.add(pid)
                    try:
                        for tool, payload in (
                            ("autosave", {}),
                            ("archive-restore", {}),
                            ("templates", {"save": {"name": "Brand A"}}),
                        ):
                            status, _, _ = req(
                                "POST",
                                f"/api/projects/{pid}/tools/{tool}",
                                json.dumps(payload),
                                **headers,
                            )
                            self.assertEqual(status, 409, f"{tool} must reject while project is active")
                        # Read-only health tool still responds normally.
                        status, _, _ = req("POST", "/api/tools/health", "{}", **headers)
                        self.assertEqual(status, 200)
                    finally:
                        with server.lock:
                            server.active.discard(pid)
                finally:
                    server.shutdown()

    def test_publishing_readiness_covers_all_eight_platforms_without_mutating_profiles(self):
        self.assertEqual(
            set(clipops_social.PROFILES),
            {"instagram_reels", "facebook_reels", "tiktok", "youtube_shorts"},
        )
        destinations = clipops_social.PUBLISHING_DESTINATIONS
        self.assertEqual(
            set(destinations),
            {"tiktok", "instagram", "facebook", "youtube", "threads", "linkedin", "x", "bluesky"},
        )
        report = clipops_social.evaluate_publish_readiness("x", caption="x" * 300, duration_s=45)
        self.assertFalse(report["posted"])
        self.assertFalse(report["auto_publish"])
        self.assertFalse(report["ok"])
        self.assertTrue(any(w["code"] == "caption_too_long" for w in report["warnings"]))
        self.assertEqual(report["max_chars"], 280)

    def test_queue_job_blocks_while_mutating_tool_is_in_flight(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pid = "d" * 32
            (root / pid).mkdir()
            engine = Mock()
            engine.get_project.return_value = {
                "id": pid,
                "name": "Lock race project",
                "source": {"name": "clip.mp4", "duration": 10},
                "status": "review",
                "segments": [],
                "candidates": [],
            }
            entered = threading.Event()
            release = threading.Event()

            def slow_tool(*args, **kwargs):
                entered.set()
                release.wait(timeout=5)
                return {"tool": "autosave", "summary": "ok", "seconds": 0.01, "result": {}}

            with DeskServer(0, root, engine) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    def req(method, path, body=None, **headers):
                        conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                        try:
                            conn.request(method, path, body=body, headers=headers)
                            res = conn.getresponse()
                            return res.status, dict(res.getheaders()), res.read()
                        finally:
                            conn.close()

                    _, hdrs, _ = req("GET", "/")
                    cookie = SimpleCookie(hdrs["Set-Cookie"])
                    auth = {"Cookie": "; ".join(f"{k}={v.value}" for k, v in cookie.items())}
                    _, _, sess = req("GET", "/api/session", **auth)
                    headers = {
                        **auth,
                        "Origin": f"http://127.0.0.1:{server.server_port}",
                        "X-ClipOps-CSRF": json.loads(sess)["csrf"],
                        "Content-Type": "application/json",
                    }
                    with patch("studio.studio_tools.run_tool", side_effect=slow_tool):
                        tool_thread = threading.Thread(
                            target=req,
                            args=("POST", f"/api/projects/{pid}/tools/autosave", "{}"),
                            kwargs=headers,
                        )
                        tool_thread.start()
                        self.assertTrue(entered.wait(timeout=3))
                        from studio import RequestError
                        with self.assertRaises(RequestError) as ctx:
                            server.queue_job(pid, 1)
                        self.assertEqual(ctx.exception.status, 409)
                        release.set()
                        tool_thread.join(timeout=5)
                finally:
                    release.set()
                    server.shutdown()

    def test_windows_launcher_supports_native_python_and_parses_cleanly(self):
        script = Path(__file__).parent / "START_CLIPOPS_WINDOWS.ps1"
        text = script.read_text(encoding="utf-8")
        self.assertIn(r".venv\Scripts\python.exe", text)
        self.assertIn("ffmpeg.exe", text)
        self.assertIn("ffprobe.exe", text)
        self.assertIn("sys.version_info >= (3, 11)", text)
        self.assertIn("import PIL", text)
        self.assertIn("CLIPOPS_PORT", text)
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if ps:
            cmd = (
                "$t=$null;$e=$null;"
                f"[void][System.Management.Automation.Language.Parser]::ParseFile('{script}',[ref]$t,[ref]$e);"
                "if($e.Count -gt 0){$e|ForEach-Object{Write-Host $_};exit 1}"
            )
            proc = subprocess.run([ps, "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class Purple3DUISourceContractTests(unittest.TestCase):
    def test_index_has_cosmos_canvas_and_command_palette_without_inline_styles(self):
        html = (Path(__file__).parent / "studio" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<canvas id="cosmos-stage"', html)
        self.assertIn('data-action="palette"', html)
        self.assertNotIn('style="', html)
        self.assertNotIn("<style", html)

    def test_css_defines_purple_cosmic_tokens_and_motion_safeguards(self):
        css = (Path(__file__).parent / "studio" / "studio.css").read_text(encoding="utf-8")
        self.assertIn("--bg-deep:", css)
        self.assertIn("--purple:", css)
        self.assertIn(".cosmos-stage", css)
        self.assertIn(".timeline-playhead", css)
        self.assertIn("prefers-reduced-motion", css)

    def test_app_js_fixes_caption_newlines_adds_platforms_and_avoids_inline_styles(self):
        js = (Path(__file__).parent / "studio" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn(r".join('\\n\\n')", js)
        self.assertIn(r".join('\n\n')", js)
        for platform in ("linkedin", "x", "bluesky"):
            self.assertIn(f"{platform}:{{label:", js)
        self.assertIn("initCosmos3D", js)
        self.assertIn("openCommandPalette", js)
        self.assertIn("MAX_PUBLISH_CAPTION", js)
        self.assertIn("state.transfer?.active", js)
        self.assertNotIn("state.captionUndo", js)
        self.assertNotIn('style="', js)


if __name__ == "__main__":
    unittest.main()
