#!/usr/bin/env python3
"""Exercise opt-in captionless imports using a generated local-only fixture."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pilot
from studio import DeskServer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chromium', default=None)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='clipops-visual-import-') as tmp:
        work = Path(tmp)
        root = work / 'projects'
        source_dir = work / 'source'
        source_dir.mkdir()
        source = source_dir / 'synthetic.mp4'
        transcript = work / 'caption.json'
        transcript.write_text(json.dumps({'segments': [{'start': 0, 'end': 2, 'text': 'Example'}]}))
        subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                        '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=24:duration=14',
                        '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=14',
                        '-c:v', 'libx264', '-preset', 'ultrafast', '-threads', '2',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', str(source)], check=True)
        with DeskServer(0, root, pilot, source_dir=source_dir) as server, sync_playwright() as playwright:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            executable = args.chromium or shutil.which('google-chrome') or shutil.which('chromium')
            browser = playwright.chromium.launch(executable_path=executable, headless=True,
                                                  args=['--disable-dev-shm-usage'])
            try:
                url = f'http://127.0.0.1:{server.server_port}'
                ctx = browser.new_context(viewport={'width': 1200, 'height': 900})
                ctx.route('**/*', lambda route: route.continue_()
                          if urlparse(route.request.url).netloc == f'127.0.0.1:{server.server_port}' else route.abort())
                page = ctx.new_page()
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(url)
                page.get_by_role('button', name='Import project').first.click()
                form = page.locator('#import-form')
                expect(form.locator('[name="visual_only"]')).not_to_be_checked()
                form.locator('[name="local"]').select_option('synthetic.mp4')
                form.locator('[name="rights"]').check()
                form.locator('[name="count"]').fill('0')
                form.get_by_role('button', name='Import & process').click()
                expect(page.locator('#dialog .error-banner')).to_contain_text('Choose a timed transcript')
                assert pilot.list_projects(root) == []
                form.locator('[name="visual_only"]').check()
                form.locator('[name="transcript"]').set_input_files(str(transcript))
                form.get_by_role('button', name='Import & process').click()
                expect(page.locator('#dialog .error-banner')).to_contain_text('Choose a transcript or captionless')
                assert pilot.list_projects(root) == []
                form.locator('[name="transcript"]').set_input_files([])
                form.get_by_role('button', name='Import & process').click()
                expect(page.locator('[data-clip]').first).to_be_visible(timeout=60000)
                local_job = page.url.rsplit('/', 1)[-1]
                local = pilot.get_project(root, local_job)
                assert local['visual_only'] is True and local['segments'] == []
                assert 'No speech meaning' in ' '.join(local['candidates'][0]['rationale'])
                assert pilot.load_json(pilot.project_dir(root, local_job) / pilot.PROJECT_FILE)['source_reference']

                page.get_by_role('link', name='Project library', exact=True).click()
                page.get_by_role('button', name='Import project').first.click()
                form = page.locator('#import-form')
                expect(form.locator('[name="visual_only"]')).not_to_be_checked()
                form.locator('[name="video"]').set_input_files(str(source))
                form.locator('[name="visual_only"]').check()
                form.locator('[name="rights"]').check()
                form.locator('[name="count"]').fill('0')
                form.get_by_role('button', name='Import & process').click()
                expect(page.locator('[data-clip]').first).to_be_visible(timeout=60000)
                upload_job = page.url.rsplit('/', 1)[-1]
                assert upload_job != local_job
                uploaded = pilot.get_project(root, upload_job)
                assert uploaded['visual_only'] is True and uploaded['segments'] == []
                assert pilot.load_json(pilot.project_dir(root, upload_job) / pilot.PROJECT_FILE)['source_reference'] is None
                assert not errors, errors
                print('Opt-in visual-only local and resumable uploads passed; incompatible transcript was rejected')
            finally:
                browser.close()
                server.shutdown()


if __name__ == '__main__':
    main()
