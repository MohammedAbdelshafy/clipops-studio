#!/usr/bin/env python3
"""Browser smoke for the human-confirmed multi-account publishing handoff."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import DeskServer

PROJECT_ID = "d" * 32
PROJECT = {
    "id": PROJECT_ID,
    "name": "Multi-account browser fixture",
    "status": "review",
    "style": "business",
    "platform": "reels",
    "audience": "general",
    "source": {"name": "authorized-fixture.mp4", "duration": 18.0,
               "dimensions": [1080, 1920]},
    "segments": [],
    "candidates": [{
        "id": "c01", "start": 0.0, "end": 12.0,
        "title": "One approved clip", "description": "Source-grounded caption",
        "cta": "Read the details", "review": "approved", "editor": "QA",
        "rendered": True, "qc": {"passed": True, "checks": []},
        "render": {"duration": 12.0, "dimensions": [1080, 1920]},
    }],
}


class FixtureEngine:
    def list_projects(self, root):
        return [deepcopy(PROJECT)]

    def get_project(self, root, project_id):
        if project_id != PROJECT_ID:
            raise FileNotFoundError("Project not found")
        return deepcopy(PROJECT)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", default=None)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="clipops-publishing-browser-") as temp:
        root = Path(temp)
        project_dir = root / PROJECT_ID
        project_dir.mkdir()
        (project_dir / "project.json").write_text(json.dumps({
            "id": PROJECT_ID, "name": PROJECT["name"],
            "source": PROJECT["source"], "candidates": PROJECT["candidates"],
            "segments": [], "transcript_file": None,
        }), encoding="utf-8")
        with DeskServer(0, root, FixtureEngine()) as server, sync_playwright() as playwright:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            browser_args = {"headless": True}
            if args.chromium:
                browser_args["executable_path"] = args.chromium
            browser = playwright.chromium.launch(**browser_args)
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.add_init_script("""if (!sessionStorage.getItem('clipops-test-seeded')) {
              localStorage.setItem('clipops-publish-destinations', JSON.stringify([
                null,
                {id:'bad-platform',platform:'javascript:alert(1)',label:'Bad destination'},
                {id:'valid-html',platform:'tiktok',label:'<img src=x onerror=alert(1)>'}
              ]));
              localStorage.setItem('clipops-publish-marks', JSON.stringify({
                'c01:valid-html':true,'not-a-clip:valid-html':true
              }));
              localStorage.setItem('clipops-publish-captions', JSON.stringify({
                'c01:valid-html':'<img src=x onerror=alert(1)>','not-a-clip:valid-html':'ignored'
              }));
              sessionStorage.setItem('clipops-test-seeded','yes');
            }""")
            page.goto(f"http://127.0.0.1:{server.server_port}/#publish/{PROJECT_ID}")
            expect(page.get_by_role("heading", name="Publishing desk")).to_be_visible()
            expect(page.get_by_role("heading", name="One approved clip")).to_be_visible()
            expect(page.locator(".publish-account-list img")).to_have_count(0)
            expect(page.locator(".publish-target img")).to_have_count(0)
            expect(page.locator(".publish-target")).to_have_count(1)
            expect(page.locator(".publish-target [data-publish-caption]")).to_have_value("<img src=x onerror=alert(1)>")
            expect(page.locator(".publish-target").get_by_text("Marked posted by you")).to_be_visible()

            # Clear the hostile-but-valid text fixture; start the functional account flow fresh.
            page.evaluate("""() => {
              ['clipops-publish-destinations','clipops-publish-marks','clipops-publish-captions']
                .forEach(key => localStorage.removeItem(key));
            }""")
            page.reload()
            expect(page.locator(".publish-target")).to_have_count(0)

            # Two distinct TikTok accounts are supported; no platform login is asked for.
            page.locator('#destination-form select[name="platform"]').select_option("tiktok")
            page.locator('#destination-form input[name="label"]').fill("@brand_primary")
            page.locator("#destination-form button").click()
            expect(page.get_by_text("@brand_primary").first).to_be_visible()
            page.locator('#destination-form select[name="platform"]').select_option("tiktok")
            page.locator('#destination-form input[name="label"]').fill("@brand_secondary")
            page.locator("#destination-form button").click()
            page.locator('#destination-form select[name="platform"]').select_option("instagram")
            page.locator('#destination-form input[name="label"]').fill("Brand Instagram")
            page.locator("#destination-form button").click()
            expect(page.locator(".publish-target")).to_have_count(3)

            targets = page.locator(".publish-target")
            primary = targets.filter(has_text="@brand_primary")
            secondary = targets.filter(has_text="@brand_secondary")
            expect(primary).to_be_visible()
            expect(secondary).to_be_visible()
            primary_caption = primary.locator("[data-publish-caption]")
            secondary_caption = secondary.locator("[data-publish-caption]")
            primary_caption.fill("Primary account caption.")
            secondary_caption.fill("Secondary account caption.")
            expect(primary_caption).to_have_value("Primary account caption.")
            expect(secondary_caption).to_have_value("Secondary account caption.")

            # Platform links are external human handoffs, never credential forms.
            links = primary.get_by_role("link", name="Open TikTok upload")
            expect(links).to_have_attribute("target", "_blank")
            expect(links).to_have_attribute("rel", "noopener noreferrer")
            expect(page.locator('input[type="password"]')).to_have_count(0)
            expect(page.locator('input[name*="token" i], input[name*="password" i]')).to_have_count(0)

            # The operator checklist is explicitly user-declared, not platform verification.
            primary.get_by_role("button", name="Mark posted").click()
            expect(primary.get_by_text("Marked posted by you")).to_be_visible()
            expect(page.locator("#notice")).to_contain_text("ClipOps has not verified the live post.")
            expect(page.locator(".publish-note")).to_contain_text("not platform verification")

            # Refresh proves destinations, separate captions and local marks persist.
            page.reload()
            expect(page.locator(".publish-target")).to_have_count(3)
            primary = page.locator(".publish-target").filter(has_text="@brand_primary")
            secondary = page.locator(".publish-target").filter(has_text="@brand_secondary")
            expect(primary.locator("[data-publish-caption]")).to_have_value("Primary account caption.")
            expect(secondary.locator("[data-publish-caption]")).to_have_value("Secondary account caption.")
            expect(primary.get_by_text("Marked posted by you")).to_be_visible()

            page.locator(".publish-account-list .list-row").filter(has_text="@brand_primary").get_by_role("button", name="Remove").click()
            expect(page.locator(".publish-target")).to_have_count(2)
            expect(page.get_by_text("@brand_primary")).to_have_count(0)
            expect(page.get_by_text("@brand_secondary").first).to_be_visible()

            page.set_viewport_size({"width": 390, "height": 844})
            expect(page.get_by_role("heading", name="Publishing desk")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile publishing desk overflows horizontally"
            assert not errors, "Unexpected browser errors: " + repr(errors)
            browser.close()
            server.shutdown()
            thread.join(timeout=3)
    print("Multi-account destinations, separate captions, manual checklist, persistence and safe links passed.", flush=True)


if __name__ == "__main__":
    main()
