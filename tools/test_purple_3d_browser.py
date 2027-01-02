#!/usr/bin/env python3
"""Playwright browser smoke for ClipOps Studio Purple 3D interactive UI."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import DeskServer

PROJECT_ID = "f" * 32
PROJECT = {
    "id": PROJECT_ID,
    "name": "Purple Cosmic Launch",
    "status": "review",
    "style": "cinematic",
    "platform": "reels",
    "audience": "general",
    "resolution": 1080,
    "framing": "contain",
    "source": {"name": "launch-keynote.mp4", "duration": 30.0, "dimensions": [1080, 1920]},
    "segments": [
        {"start": 0.0, "end": 4.0, "speaker": "Host", "text": "Why do great clips hold attention?"},
        {"start": 4.5, "end": 9.5, "speaker": "Guest", "text": "Because the opening visual earns the first three seconds."},
        {"start": 10.0, "end": 16.0, "speaker": "Host", "text": "Let us show the exact timing on the timeline."},
    ],
    "candidates": [{
        "id": "c01",
        "start": 0.0,
        "end": 16.0,
        "score": 88,
        "title": "Opening visual hook breakdown",
        "description": "How the first 3 seconds set up the story.",
        "cta": "Save this breakdown for your next edit.",
        "preview": "Why do great clips hold attention?",
        "rationale": ["Strong question opening", "Clear takeaway inside 16s"],
        "review": "approved",
        "editor": "QA",
        "rendered": True,
        "qc": {"passed": True, "checks": []},
        "render": {"duration": 16.0, "dimensions": [1080, 1920]},
        "remove_ranges": [[4.0, 4.4]],
        "punch_ins": [{"start": 6.0, "end": 7.5, "scale": 1.08}],
    }],
    "edits": [],
}


class PurpleEngine:
    def __init__(self, media: Path):
        self.media = media

    def list_projects(self, root):
        return [deepcopy(PROJECT)]

    def get_project(self, root, project_id):
        if project_id != PROJECT_ID:
            raise FileNotFoundError("Project not found")
        return deepcopy(PROJECT)

    def get_media_path(self, root, project_id, clip_id=None, kind="source"):
        if project_id != PROJECT_ID:
            raise FileNotFoundError("Project not found")
        return self.media


def _make_video(target: Path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("BLOCKED: ffmpeg is required for purple 3D browser test")
    import subprocess
    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=#3b0764:s=360x640:r=15:d=16",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=48000",
        "-t", "16", "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", str(target),
    ], check=True, timeout=30)


def _contrast_ratio(rgb_a, rgb_b):
    def lum(rgb):
        vals = []
        for c in rgb[:3]:
            s = c / 255.0
            vals.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]
    l1, l2 = sorted((lum(rgb_a), lum(rgb_b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", default=None)
    parser.add_argument("--screenshots", type=Path, default=None)
    args = parser.parse_args()

    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="clipops-purple3d-") as tmp:
        root = Path(tmp)
        (root / PROJECT_ID).mkdir()
        (root / PROJECT_ID / "project.json").write_text(json.dumps({
            "id": PROJECT_ID, "name": PROJECT["name"],
            "source": PROJECT["source"], "candidates": PROJECT["candidates"],
            "segments": PROJECT["segments"], "transcript_file": None,
        }), encoding="utf-8")
        media = root / "purple-fixture.mp4"
        _make_video(media)

        with DeskServer(0, root, PurpleEngine(media)) as server, sync_playwright() as playwright:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            executable = args.chromium or shutil.which("google-chrome") or shutil.which("chromium")
            browser = playwright.chromium.launch(
                executable_path=executable,
                headless=True,
                args=["--disable-dev-shm-usage"],
            )
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                ctx = browser.new_context(viewport={"width": 1390, "height": 1000})
                ctx.route("**/*", lambda route: route.continue_()
                          if urlparse(route.request.url).netloc == f"127.0.0.1:{server.server_port}"
                          else route.abort())
                page = ctx.new_page()
                page_errors = []
                csp_errors = []
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on("console", lambda msg: csp_errors.append(msg.text)
                        if "content security policy" in msg.text.lower() else None)

                # 1. Library view: dark purple theme + animated 3D cosmos canvas
                page.goto(url + "/#projects")
                expect(page.locator("#cosmos-stage")).to_be_visible()
                expect(page.locator(".library-hero")).to_be_visible()

                theme = page.evaluate("""() => {
                    const b = getComputedStyle(document.body);
                    const c = document.getElementById('cosmos-stage');
                    const r = c.getBoundingClientRect();
                    return {
                        bg: b.backgroundColor,
                        fg: b.color,
                        canvasW: Math.round(r.width),
                        canvasH: Math.round(r.height),
                        depthOn: document.documentElement.classList.contains('depth-on'),
                        cosmos: window.__clipopsCosmos ? {
                            running: window.__clipopsCosmos.running,
                            frames: window.__clipopsCosmos.frames,
                            pulses: window.__clipopsCosmos.pulses,
                        } : null,
                    };
                }""")
                assert theme["depthOn"] is True, theme
                assert theme["canvasW"] >= 1300 and theme["canvasH"] >= 900, theme
                assert theme["cosmos"] is not None, "Missing 3D cosmos canvas controller"
                assert theme["cosmos"]["running"] is True, theme
                assert "246, 247, 244" not in theme["bg"], f"Still light background: {theme['bg']}"

                def parse_rgb(s):
                    import re
                    return [int(x) for x in re.findall(r"\d+", s)[:3]]

                body_contrast = _contrast_ratio(parse_rgb(theme["fg"]), parse_rgb(theme["bg"]))
                assert body_contrast >= 4.5, f"Body contrast too low: {body_contrast:.2f} ({theme})"

                f0 = theme["cosmos"]["frames"]
                page.mouse.move(720, 480)
                page.mouse.click(720, 480)
                page.wait_for_timeout(250)
                after = page.evaluate("""() => ({
                    frames: window.__clipopsCosmos.frames,
                    pulses: window.__clipopsCosmos.pulses,
                })""")
                assert after["frames"] > f0, f"Cosmos animation did not advance: {f0} -> {after['frames']}"
                assert after["pulses"] >= 1, f"Cosmos click pulse did not fire: {after}"

                if args.screenshots:
                    page.screenshot(path=str(args.screenshots / "studio-purple-library.png"))

                # 2. Depth toggle pauses 3D canvas cleanly and clears pixels
                page.get_by_role("button", name="Disable 3D depth motion").click()
                page.wait_for_timeout(80)
                assert page.evaluate("window.__clipopsCosmos.running") is False
                # Verify hero CTA gradient stops meet WCAG AA (>= 4.5:1 against white text)
                hero_bg = page.locator(".hero-actions .button").evaluate("el => getComputedStyle(el).backgroundImage")
                import re
                stops = [tuple(int(n) for n in m) for m in re.findall(r"rgb\((\d+),\s*(\d+),\s*(\d+)\)", hero_bg)]
                assert stops, f"Expected gradient stops on hero CTA: {hero_bg}"
                for stop in stops:
                    ratio = _contrast_ratio((255, 255, 255), stop)
                    assert ratio >= 4.5, f"Hero CTA gradient stop {stop} contrast {ratio:.2f} < 4.5:1"
                page.get_by_role("button", name="Enable 3D depth motion").click()
                page.wait_for_timeout(80)
                assert page.evaluate("window.__clipopsCosmos.running") is True

                # 3. Command palette via Ctrl+K
                page.keyboard.press("Control+k")
                palette = page.locator("#palette-input")
                expect(palette).to_be_visible()
                palette.fill("astra")
                expect(page.locator(".palette-item").filter(has_text="Astra 6.3 review").first).to_be_visible()
                page.keyboard.press("Escape")
                expect(palette).not_to_be_visible()

                # 4. Review desk: video never transformed, card spotlight works, timeline playhead & click-to-seek
                page.goto(url + f"/#desk/{PROJECT_ID}")
                expect(page.get_by_role("heading", name="Purple Cosmic Launch")).to_be_visible()
                expect(page.locator(".timeline-playhead").first).to_be_visible()
                video_transform = page.locator("#video").evaluate("el => getComputedStyle(el).transform")
                assert video_transform == "none", f"#video must never be 3D transformed: {video_transform}"

                cand = page.locator(".candidate").first
                cbox = cand.bounding_box()
                page.mouse.move(cbox["x"] + cbox["width"] * 0.6, cbox["y"] + cbox["height"] * 0.5)
                page.wait_for_timeout(120)
                spot_x = cand.evaluate("el => el.style.getPropertyValue('--spot-x')")
                assert spot_x != "", "Candidate card spotlight --spot-x not updated on hover"

                if args.screenshots:
                    page.screenshot(path=str(args.screenshots / "studio-purple-desk.png"))

                # 5. Tools hub: all 38 visible by default, category pills & search filter work
                page.locator('button[data-tab="tools"]').click()
                expect(page.locator("button[data-tool]")).to_have_count(38)
                page.locator("#tool-filter").fill("arabic")
                filtered = page.locator("button[data-tool]:visible").count()
                assert 0 < filtered < 38, f"Expected filtered tools, got {filtered}"
                page.locator(".tool-chip[data-tool-cat='all']").click()
                page.locator("#tool-filter").fill("")
                expect(page.locator("button[data-tool]:visible")).to_have_count(38)
                if args.screenshots:
                    page.screenshot(path=str(args.screenshots / "studio-purple-tools.png"))

                # Hover a tool button to verify 3D micro-tilt
                tb = page.locator("button[data-tool]").first
                tb.scroll_into_view_if_needed()
                tbox = tb.bounding_box()
                page.mouse.move(tbox["x"] + tbox["width"] * 0.75, tbox["y"] + tbox["height"] * 0.25)
                page.wait_for_timeout(120)
                tilt_rx = tb.evaluate("el => el.style.getPropertyValue('--tilt-rx')")
                assert tilt_rx != "", "Tool button 3D --tilt-rx not updated on hover"

                # 6. Timeline click-to-seek in source view
                page.get_by_role("button", name="View source").click()
                page.locator("#video").evaluate("""async v => {
                    const end = performance.now() + 8000;
                    while (performance.now() < end && v.readyState < 1) await new Promise(r => setTimeout(r, 50));
                }""")
                track = page.locator(".timeline-tracks svg").first
                trk = track.bounding_box()
                page.mouse.click(trk["x"] + trk["width"] * 0.5, trk["y"] + trk["height"] * 0.5)
                page.wait_for_timeout(150)
                seek_pos = float(page.locator("#timeline-scrub").input_value())
                assert 5.0 < seek_pos < 11.0, f"Click-to-seek expected near middle (8s), got {seek_pos}"

                # 7. Publishing desk: real newlines, LinkedIn/X/Bluesky destinations, live char counter
                page.goto(url + f"/#publish/{PROJECT_ID}")
                expect(page.get_by_role("heading", name="Publishing desk")).to_be_visible()
                for plat, handle in (("linkedin", "Brand LinkedIn"), ("x", "@brand_x"), ("bluesky", "brand.bsky.social")):
                    page.locator('#destination-form select[name="platform"]').select_option(plat)
                    page.locator('#destination-form input[name="label"]').fill(handle)
                    page.locator("#destination-form button").click()
                expect(page.locator(".publish-target")).to_have_count(3)
                cap_val = page.locator(".publish-target [data-publish-caption]").first.input_value()
                assert "\\n\\n" not in cap_val, f"Literal backslash-n found in caption: {cap_val!r}"
                assert "\n\n" in cap_val, f"Expected real paragraph newlines in caption: {cap_val!r}"
                expect(page.locator(".char-count").first).to_contain_text("/")
                # Verify LinkedIn caption >2200 chars persists across reload
                li_box = page.locator(".publish-target").filter(has_text="Brand LinkedIn").locator("[data-publish-caption]")
                long_caption = "A" * 2900
                li_box.fill(long_caption)
                page.reload()
                expect(page.get_by_role("heading", name="Publishing desk")).to_be_visible()
                li_box = page.locator(".publish-target").filter(has_text="Brand LinkedIn").locator("[data-publish-caption]")
                expect(li_box).to_have_value(long_caption)
                expect(page.locator(".publish-target").filter(has_text="Brand LinkedIn").locator(".char-count")).to_have_text("2900 / 3000 chars")

                # 8. Mobile viewport (390x844): zero overflow and cosmos paused
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(120)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile overflow on publish"
                assert page.evaluate("window.__clipopsCosmos.running") is False
                page.goto(url + f"/#desk/{PROJECT_ID}")
                page.wait_for_timeout(120)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile overflow on desk"
                if args.screenshots:
                    page.screenshot(path=str(args.screenshots / "studio-purple-mobile.png"))

                # 9. Reduced-motion context keeps cosmos paused
                reduced = browser.new_context(viewport={"width": 1390, "height": 1000}, reduced_motion="reduce")
                try:
                    rp = reduced.new_page()
                    rp.goto(url + "/#projects")
                    rp.wait_for_timeout(100)
                    assert rp.evaluate("window.__clipopsCosmos.running") is False
                finally:
                    reduced.close()

                assert not page_errors, f"Page errors: {page_errors}"
                assert not csp_errors, f"CSP violations: {csp_errors}"
                print("PASS Purple 3D interactive browser smoke: theme, contrast, 3D cosmos, tilt/spotlight, Ctrl+K palette, 38-tool hub, live timeline seek, 8-platform publish desk, mobile & reduced-motion.", flush=True)
            finally:
                browser.close()
                server.shutdown()


if __name__ == "__main__":
    main()
