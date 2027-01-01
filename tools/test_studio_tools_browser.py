#!/usr/bin/env python3
"""Chromium smoke for Studio tools, storyboard, social intelligence and approval artifacts."""
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import DeskServer

PROJECT_ID = "d" * 32
PROJECT = {
    "id": PROJECT_ID, "name": "Round Four UI Smoke",
    "platform": "reels", "status": "review", "busy": False,
    "progress": 100, "ranked": True, "audience": "general",
    "resolution": 1080, "framing": "center",
    "source": {"name": "smoke-source.mp4", "duration": 1.0,
               "dimensions": [320, 240]},
    "segments": [
        {"start": 0.0, "end": 0.5, "text": "A short synthetic smoke test."},
        {"start": 0.5, "end": 1.0, "text": "No customer footage is included."},
    ],
    "candidates": [{
        "id": "smoke-clip", "start": 0.0, "end": 1.0,
        "title": "Synthetic UI smoke", "preview": "Synthetic UI smoke",
        "score": 90, "rationale": ["Generated synthetic source fixture."],
        "review": "approved", "editor": "Smoke reviewer", "rendered": True,
        "remove_ranges": [], "punch_ins": [], "render": {"duration": 1.0},
    }],
    "edits": [], "created_at": "2026-12-22T00:00:00Z",
    "updated_at": "2026-12-22T00:00:00Z",
}


class SmokeEngine:
    def __init__(self, media):
        self.media = Path(media)

    def get_project(self, root, project_id):
        if project_id != PROJECT_ID:
            raise FileNotFoundError("unknown smoke project")
        return json.loads(json.dumps(PROJECT))

    def list_projects(self, root):
        return [self.get_project(root, PROJECT_ID)]

    def get_media_path(self, root, project_id, clip_id=None, kind="source"):
        if project_id != PROJECT_ID:
            raise FileNotFoundError("unknown smoke project")
        return self.media


def make_fixture(path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for the browser smoke test")
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=black:s=320x240:r=15:d=1",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", str(path),
    ]
    subprocess.run(command, check=True, timeout=20,
                   stdin=subprocess.DEVNULL, capture_output=True)
    if not path.is_file() or path.stat().st_size <= 0:
        raise RuntimeError("synthetic source fixture was not created")


def main():
    if not shutil.which("ffmpeg"):
        raise SystemExit("BLOCKED: ffmpeg is not installed")
    with tempfile.TemporaryDirectory(prefix="clipops-r4-browser-") as tmp:
        root = Path(tmp)
        project_dir = root / PROJECT_ID
        project_dir.mkdir()
        transcript_name = "transcript-" + ("a" * 32) + ".json"
        (project_dir / transcript_name).write_text(json.dumps([
            {"start": 0.0, "end": 0.5, "text": "A short synthetic smoke test."},
            {"start": 0.5, "end": 1.0, "text": "No customer footage is included."},
        ]), encoding="utf-8")
        (project_dir / "project.json").write_text(json.dumps({
            "id": PROJECT_ID,
            "transcript_file": transcript_name,
            "source": {"duration": 1.0},
            "candidates": PROJECT["candidates"],
        }), encoding="utf-8")
        media = root / "smoke-source.mp4"
        make_fixture(media)
        server = DeskServer(0, root, SmokeEngine(media))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        logger = logging.getLogger("clipops")
        before_handlers = set(logger.handlers)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=os.environ.get("CLIPOPS_CHROMIUM") or None,
                    headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
                context = browser.new_context(viewport={"width": 1365, "height": 950},
                                               accept_downloads=True)
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                url = f"http://127.0.0.1:{server.server_port}"
                page.goto(url)
                page.goto(url + f"/#desk/{PROJECT_ID}")
                expect(page.get_by_role("heading", name="Round Four UI Smoke")).to_be_visible(timeout=10000)
                page.locator('button[data-tab="tools"]').click()
                expect(page.locator("button[data-tool]")).to_have_count(38)

                tools = [
                    "transcript-edit", "reframe", "caption-ass", "brand-check",
                    "proxy-generate", "approval-pack", "watermark-plan",
                    "archive-restore", "autosave", "render-cache",
                    "update-check", "config-logging", "storyboard", "beat-preview", "astra-review", "social-intel", "local-ai",
                    "instruction-plan", "social-pack", "meta-pack", "loop-plan",
                ]
                for tool in tools:
                    button = page.locator(f'button[data-tool="{tool}"]')
                    expect(button).to_be_visible()
                    if tool == "transcript-edit":
                        page.locator("#tool-delete-indexes").fill("1 2")
                        page.locator("#tool-delete-ranges").fill("0.5, 0.9")
                    elif tool == "instruction-plan":
                        page.locator("#tool-instruction").fill(
                            "find strongest 2 moments, 30-60 second vertical clips, Arabic captions, export approved")
                    elif tool in ("social-pack", "meta-pack"):
                        page.locator("#tool-locale").fill("Cairo, Egypt")
                    tool_response = None
                    if tool in ("social-pack", "meta-pack"):
                        with page.expect_response(lambda response:
                                response.url.endswith("/tools/" + tool)
                                and response.request.method == "POST") as response_info:
                            button.click()
                        tool_response = response_info.value.json()
                    else:
                        button.click()
                    expect(page.locator(".tool-result h3")).to_have_text(tool, timeout=45000)
                    expect(page.locator(".tool-progress")).to_have_count(0)
                    summary = page.locator(".tool-result p").first.inner_text()
                    assert summary.strip(), f"{tool} returned no plain-language result"
                    if tool == "caption-ass":
                        with page.expect_download(timeout=10000) as download:
                            page.locator(".tool-artifacts a").filter(has_text="ASS captions").click()
                        assert download.value.suggested_filename.endswith(".ass")
                    elif tool == "archive-restore":
                        with page.expect_download(timeout=10000) as download:
                            page.locator(".tool-artifacts a").filter(has_text="backup").click()
                        assert download.value.suggested_filename.endswith(".zip")
                    elif tool == "autosave":
                        with page.expect_download(timeout=10000) as download:
                            page.locator(".tool-artifacts a").filter(has_text="autosave").click()
                        assert download.value.suggested_filename.endswith(".json")
                    elif tool == "proxy-generate":
                        with page.expect_download(timeout=10000) as download:
                            page.locator(".tool-artifacts a").filter(has_text="proxy").click()
                        assert download.value.suggested_filename.endswith(".mp4")
                    elif tool == "approval-pack":
                        with page.expect_popup() as popup:
                            page.locator(".tool-artifacts a").filter(has_text="approval page").click()
                        approval_page = popup.value
                        expect(approval_page.locator("h1")).to_have_text("Synthetic UI smoke")
                        expect(approval_page.locator("video")).to_be_visible()
                        approval_page.close()
                    elif tool == "storyboard":
                        with page.expect_popup() as popup:
                            page.locator(".tool-artifacts a").filter(has_text="Open storyboard review").click()
                        storyboard_page = popup.value
                        expect(storyboard_page.locator("h1")).to_contain_text("beat storyboard")
                        expect(storyboard_page.locator(".beat")).to_have_count(2)
                        storyboard_page.close()
                    elif tool == "beat-preview":
                        beat_result = json.loads(page.locator(".tool-json").inner_text())
                        print("BEAT_PREVIEW_RESULT " + json.dumps(beat_result, ensure_ascii=False), flush=True)
                        assert beat_result.get("failure_count") == 0, beat_result
                        assert beat_result.get("rendered_count", 0) + beat_result.get("cached_count", 0) == 2, beat_result
                        assert beat_result.get("requested_framing") == "center"
                        assert beat_result.get("preview_framing") == "contain"
                        assert beat_result.get("framing_fallback_applied") is True
                        with page.expect_popup() as popup:
                            page.locator(".tool-artifacts a").filter(has_text="Open beat preview review").click()
                        beat_page = popup.value
                        expect(beat_page.locator("h1")).to_contain_text("beat storyboard")
                        expect(beat_page.locator(".beat video")).to_have_count(2, timeout=15000)
                        expect(beat_page.locator(".intro")).to_contain_text("review artifact only")
                        beat_page.close()
                        # A second unchanged run must reuse both independent MP4 previews.
                        page.locator('button[data-tool="beat-preview"]').click()
                        expect(page.locator(".tool-result p").first).to_contain_text(
                            "reused 2 cached preview(s)", timeout=45000
                        )
                        expect(page.locator(".tool-progress")).to_have_count(0)
                        cached_result = json.loads(page.locator(".tool-json").inner_text())
                        assert cached_result.get("failure_count") == 0, cached_result
                        assert cached_result.get("cached_count") == 2, cached_result
                        assert cached_result.get("rendered_count") == 0, cached_result
                        print("PASS beat-preview cache: second run reused both MP4/SRT/VTT bundles", flush=True)
                    elif tool == "astra-review":
                        with page.expect_download() as download:
                            page.locator(".tool-artifacts a").filter(has_text="Open Astra 6.3 review").click()
                        assert download.value.suggested_filename == "astra_clipops_review.md"
                        review_text = Path(download.value.path()).read_text(encoding="utf-8")
                        assert "# Astra 6.3" in review_text
                        assert "HUMAN REVIEW REQUIRED" in review_text
                        with page.expect_download() as json_download:
                            page.locator(".tool-artifacts a").filter(has_text="Download Astra 6.3 JSON").click()
                        assert json_download.value.suggested_filename == "astra_clipops_review.json"
                        json_report = json.loads(Path(json_download.value.path()).read_text(encoding="utf-8"))
                        assert json_report["engine"] == "astra-6.3-clipops-review"
                        assert json_report["guardrails"]["project_files_modified"] is False
                    elif tool == "social-intel":
                        with page.expect_popup() as popup:
                            page.locator(".tool-artifacts a").filter(has_text="Open daily social intelligence report").click()
                        intel_page = popup.value
                        expect(intel_page.locator("h1")).to_have_text("ClipOps Daily Social Intelligence")
                        expect(intel_page.locator("body")).to_contain_text("No analytics imported yet")
                        intel_page.close()
                    elif tool == "instruction-plan":
                        plan = json.loads(page.locator(".tool-json").inner_text())
                        assert plan.get("operations"), plan
                        assert plan.get("executes") is False, plan
                    elif tool == "social-pack":
                        pack = tool_response.get("result", {})
                        assert pack.get("posted") is False, pack
                        assert {"instagram_reels", "facebook_reels", "tiktok", "youtube_shorts"}.issubset(pack.get("variants", {})), pack
                    elif tool == "meta-pack":
                        pack = tool_response.get("result", {})
                        manifest = pack.get("manifest", {})
                        assert pack.get("posted") is False, pack
                        assert manifest.get("publish") is False and manifest.get("api_calls") == 0, manifest
                        assert manifest.get("approval", {}).get("approved") is False, manifest
                        assert "approval gate closed" in summary.lower()
                    elif tool == "loop-plan":
                        loop = json.loads(page.locator(".tool-json").inner_text())
                        assert loop.get("rendered") is False, loop
                        assert loop.get("render_command_plan") is None, loop
                    print(f"PASS {tool}: {summary[:150]}", flush=True)

                assert not errors, errors
                print("PASS Chromium: Tools tab, 21 tested modules incl. storyboard/beat cache, Astra, social intelligence, deterministic instruction planner, Meta dry-run and loop plan", flush=True)
        finally:
            server.shutdown()
            server.server_close()
            for handler in list(logger.handlers):
                if handler not in before_handlers:
                    logger.removeHandler(handler)
                    handler.flush()
                    handler.close()


if __name__ == "__main__":
    main()
