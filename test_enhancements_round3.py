"""Round-3 tests: UI wiring service, endpoints, demo, test kit (2026-12-22)."""
import json
import shutil
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from pathlib import Path
from unittest.mock import Mock, patch

import clipops_studio_tools as tools

PROJECT = {
    "id": "b" * 32, "name": "Demo", "platform": "reels", "status": "review",
    "source": {"name": "src.mp4", "duration": 72, "dimensions": [1920, 1080]},
    "segments": [{"start": i * 6.0, "end": i * 6.0 + 5.0,
                  "text": "Why do creators fail in 3 seconds? Stop this mistake."}
                 for i in range(12)],
    "candidates": [{"id": "c01", "start": 0, "end": 16, "title": "Hook clip",
                    "review": "pending", "rendered": False}],
}


class ToolDispatch(unittest.TestCase):
    def test_all_non_media_tools_run(self):
        import logging
        media_tools = {"audio-qc", "thumbnails", "delivery-pack", "proxy-generate",
                       "approval-pack", "render-cache", "storyboard", "beat-preview", "astra-review", "ai-creative", "config-logging"}
        logger = logging.getLogger("clipops")
        before_handlers = set(logger.handlers)
        try:
            for tool in tools.TOOLS:
                if tool in media_tools:
                    continue
                with tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp) / PROJECT["id"]).mkdir()
                    out = tools.run_tool(tool, project=PROJECT,
                                         clip=PROJECT["candidates"][0], root=tmp,
                                         options={"fetch": False,
                                                  "instruction": "find strongest 3 moments, vertical clips, Arabic captions"})
                self.assertEqual(out["tool"], tool)
                self.assertTrue(out["summary"])
        finally:
            for handler in list(logger.handlers):
                if handler not in before_handlers:
                    logger.removeHandler(handler)
                    handler.flush()
                    handler.close()

    def test_unknown_tool_and_friendly_error(self):
        with self.assertRaises(ValueError):
            tools.run_tool("nope")
        err = tools.friendly_error(ValueError("ffmpeg missing at /home/x/bin"))
        self.assertNotIn("/home/x", err["error"])
        self.assertIn("brew install ffmpeg", err["what_to_do"])
        self.assertTrue(err["what_was_saved"])

    def test_history_archive_eta(self):
        with tempfile.TemporaryDirectory() as tmp:
            hist = tools.ExportHistory(tmp)
            entry = hist.record(project_id="b" * 32, project_name="Demo",
                                preset="reels", profile="final",
                                clip_ids=["c01"], files=["a.zip"])
            self.assertEqual(hist.list("b" * 32)[0]["id"], entry["id"])
            archive = tools.ArchiveStore(tmp)
            archive.set_archived("b" * 32, True)
            self.assertIn("b" * 32, archive.archived_ids())
        eta = tools.eta_for_project({**PROJECT, "progress": 50})
        self.assertEqual(eta["progress_percent"], 50.0)
        self.assertLess(eta["eta_seconds_range"][0], eta["eta_seconds_range"][1])

    def test_duplicate_resets_approvals(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / ("b" * 32)
            src.mkdir()
            (src / "project.json").write_text(json.dumps(
                {**PROJECT, "candidates": [{**PROJECT["candidates"][0],
                                            "review": "approved"}]}))
            copy = tools.duplicate_project(tmp, None, "b" * 32)
            state = json.loads((Path(tmp) / copy["id"] / "project.json").read_text())
            self.assertEqual(state["candidates"][0]["review"], "pending")
            self.assertTrue(state["name"].endswith("(copy)"))


class EndpointWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from studio import DeskServer
        cls.files = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.files.cleanup)
        cls.root = Path(cls.files.name)
        (cls.root / PROJECT["id"]).mkdir()
        cls.engine = Mock()
        cls.engine.get_project.return_value = json.loads(json.dumps(PROJECT))
        cls.engine.list_projects.return_value = [json.loads(json.dumps(PROJECT))]
        cls.server = DeskServer(0, cls.root, cls.engine)
        cls.addClassCleanup(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.server.shutdown)
        cls.host = f"127.0.0.1:{cls.server.server_port}"

    def request(self, verb, path, body=None, **headers):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            conn.request(verb, path, body=body, headers=headers)
            result = conn.getresponse()
            return result.status, dict(result.getheaders()), result.read()
        finally:
            conn.close()

    def auth(self):
        _, headers, _ = self.request("GET", "/")
        cookies = SimpleCookie(headers["Set-Cookie"])
        auth = {"Cookie": "; ".join(f"{k}={v.value}" for k, v in cookies.items())}
        _, _, session = self.request("GET", "/api/session", **auth)
        return {**auth, "Origin": "http://" + self.host,
                "X-ClipOps-CSRF": json.loads(session)["csrf"],
                "Content-Type": "application/json"}

    def test_tool_endpoints_and_friendly_errors(self):
        auth = self.auth()
        status, _, body = self.request(
            "POST", f"/api/projects/{'b' * 32}/tools/hooks",
            json.dumps({"clip_id": "c01"}), **auth)
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["result"]["hooks"]), 5)
        status, _, body = self.request("POST", "/api/tools/health", "{}", **auth)
        self.assertEqual(status, 200)
        self.assertIn("checks", json.loads(body)["result"])
        status, _, body = self.request(
            "POST", f"/api/projects/{'b' * 32}/tools/nope", "{}", **auth)
        self.assertEqual(status, 400)
        payload = json.loads(body)
        self.assertTrue(payload["what_to_do"] and payload["what_was_saved"])

    def test_tool_artifact_download_and_path_traversal(self):
        auth = self.auth()
        status, _, body = self.request(
            "POST", f"/api/projects/{'b' * 32}/tools/caption-ass",
            json.dumps({"clip_id": "c01", "caption_style": "minimal"}), **auth)
        self.assertEqual(status, 200)
        artifact = json.loads(body)["result"]["artifact"]
        status, headers, content = self.request(
            "GET", f"/api/projects/{'b' * 32}/tool-files/{artifact['url']}", **auth)
        self.assertEqual(status, 200)
        self.assertIn(b"[Script Info]", content)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        status, _, _ = self.request(
            "GET", f"/api/projects/{'b' * 32}/tool-files/../outside.txt", **auth)
        self.assertEqual(status, 404)

    def test_project_edit_schedules_debounced_autosave(self):
        auth = self.auth()
        with patch("studio.studio_tools.schedule_project_autosave") as schedule:
            status, _, body = self.request(
                "POST", f"/api/projects/{'b' * 32}/edit",
                json.dumps({"candidate_id": "c01", "title": "Updated title"}), **auth)
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])
        schedule.assert_called_once_with(self.root, PROJECT)

    def test_archive_and_history_endpoints(self):
        auth = self.auth()
        status, _, _ = self.request(
            "POST", f"/api/projects/{'b' * 32}/archive",
            json.dumps({"archived": True}), **auth)
        self.assertEqual(status, 200)
        status, _, body = self.request("GET", "/api/projects", **auth)
        self.assertTrue(json.loads(body)[0]["archived"])
        status, _, body = self.request("GET", "/api/export-history", **auth)
        self.assertEqual(status, 200)
        self.assertIsInstance(json.loads(body), list)
        status, _, body = self.request("GET", f"/api/projects/{'b' * 32}", **auth)
        detail = json.loads(body)
        self.assertIn("eta", detail)
        self.assertIn("export_history", detail)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class DemoAndKit(unittest.TestCase):
    def test_ffmpeg_filter_path_escapes_windows_drive_colon(self):
        import clipops_demo
        self.assertEqual(
            clipops_demo._filter_path(r"C:\Windows\Fonts\arialbd.ttf"),
            r"C\:/Windows/Fonts/arialbd.ttf")

    def test_demo_end_to_end_small(self):
        import clipops_demo
        with tempfile.TemporaryDirectory() as tmp:
            # Shorten fixture for test speed; pipeline identical.
            original = clipops_demo.make_source
            clipops_demo.make_source = lambda dest: original(dest, seconds=72)
            try:
                result = clipops_demo.run_demo(tmp)
            finally:
                clipops_demo.make_source = original
            self.assertEqual(len(result["proposals"]), 3)
            self.assertGreater(result["rendered_bytes"], 10000)
            self.assertIn("demo-vertical.mp4", result["delivery_pack_files"])
            proof = (Path(tmp) / "proof.html").read_text()
            self.assertIn("Synthetic demo only", proof)

    def test_test_kit_report(self):
        import clipops_test_kit
        with tempfile.TemporaryDirectory() as tmp:
            report = clipops_test_kit.run_test_kit(tmp)
            self.assertTrue((Path(tmp) / "clipops-test-report.json").exists())
            self.assertTrue(report["test_render_ok"])


if __name__ == "__main__":
    unittest.main()
