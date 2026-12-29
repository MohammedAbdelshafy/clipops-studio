#!/usr/bin/env python3
"""Exercise source-timed cuts and session history through the real local desk."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pilot
from studio import DeskServer
from test_studio_browser import seek_preview


def selection(root, job):
    return pilot.get_project(root, job)['candidates'][0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chromium', default=None)
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='clipops-timeline-') as tmp:
        work = Path(tmp)
        source, transcript, root = work/'source.mp4', work/'transcript.json', work/'projects'
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-y',
                        '-f', 'lavfi', '-i', 'color=c=teal:s=320x180:r=24:d=10',
                        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=mono:sample_rate=48000',
                        '-t', '10', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                        '-shortest', str(source)], check=True)
        transcript.write_text(json.dumps({'segments': [
            {'start':0.1,'end':2.0,'text':'Opening question.'},
            {'start':3.0,'end':5.0,'text':'A complete answer.'},
            {'start':6.0,'end':9.0,'text':'A closing thought.'},
        ]}), encoding='utf-8')
        job = pilot.create_project(source, root, transcript=transcript, rights=True, name='Timeline fixture')
        candidate = {'start':0.0,'end':9.5,'title':'A complete idea','description':'','cta':'',
                     'score':75,'rationale':['Synthetic test selection']}
        with patch.object(pilot.pilot_intelligence,'rank_candidates',return_value=[candidate]):
            pilot.process_project(root, job, render_count=0)
        pilot.edit_project(root, job, candidate_id='c01', punch_ins=[{'start':4.0,'end':5.0,'scale':1.08}])
        # The punch-in is part of the fixture baseline, not a user action in
        # this browser session. Clear only its setup-time history entry.
        project_dir = pilot.project_dir(root, job)
        baseline = pilot.load_json(project_dir / pilot.PROJECT_FILE)
        baseline.pop('history', None)
        pilot.save_json(project_dir / pilot.PROJECT_FILE, baseline)
        import shutil
        shutil.rmtree(project_dir / '.clipops-history', ignore_errors=True)
        with DeskServer(0, root, pilot) as server, sync_playwright() as playwright:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            executable = args.chromium or shutil.which('google-chrome') or shutil.which('chromium')
            browser = playwright.chromium.launch(executable_path=executable, headless=True,
                                                  args=['--disable-dev-shm-usage'])
            try:
                url = f'http://127.0.0.1:{server.server_port}'
                ctx = browser.new_context(viewport={'width':1390,'height':1000})
                ctx.route('**/*', lambda route: route.continue_()
                          if urlparse(route.request.url).netloc == f'127.0.0.1:{server.server_port}' else route.abort())
                page = ctx.new_page()
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(url)
                page.goto(url + '/#desk/' + job)
                expect(page.get_by_role('heading',name='Selection timeline')).to_be_visible()
                tracks = page.get_by_role('img',name='Video and audio selection with 0 removed intervals, 3 caption cues and 1 punch-in')
                expect(tracks).to_be_visible()
                expect(page.get_by_role('button',name='Undo last edit')).to_be_disabled()
                seek_preview(page,2.2)
                page.get_by_role('button',name='Mark start').click()
                seek_preview(page,2.6)
                page.get_by_role('button',name='Mark end').click()
                page.get_by_role('button',name='Remove interval').click()
                expect(page.get_by_role('status').last).to_contain_text('Reviewed interval removed')
                cut = selection(root,job)['remove_ranges']
                assert len(cut) == 1 and len(cut[0]) == 2, cut
                assert cut[0][0] < cut[0][1], cut
                # Browser seek positions are frame-quantized; verify the requested
                # interval within the same 120 ms tolerance as seek_preview().
                assert abs(cut[0][0] - 2.2) < .12, cut
                assert abs(cut[0][1] - 2.6) < .12, cut
                expect(page.locator('.timeline-cut')).to_have_count(1)
                page.get_by_role('button',name='Undo last edit').click()
                expect(page.get_by_role('status').last).to_contain_text('Undid timing')
                assert selection(root,job)['remove_ranges'] == []
                assert len(selection(root,job)['punch_ins']) == 1
                page.get_by_role('button',name='Redo edit').click()
                expect(page.get_by_role('status').last).to_contain_text('Redid timing')
                assert selection(root,job)['remove_ranges'] == cut
                form = page.locator('#timeline-cut-form')
                form.locator('[name="start"]').fill('2.3')
                form.locator('[name="end"]').fill('2.4')
                form.get_by_role('button',name='Remove interval').click()
                expect(page.get_by_role('status').last).to_contain_text('disjoint')
                assert selection(root,job)['remove_ranges'] == cut
                detail = page.locator('#details-form')
                detail.locator('[name="start"]').fill('0.5')
                detail.get_by_role('button',name='Save clip edits').click()
                expect(page.get_by_role('status').last).to_have_text('Clip edits saved.')
                assert selection(root,job)['remove_ranges'] == []
                assert selection(root,job)['punch_ins'] == []
                page.get_by_role('button',name='Undo last edit').click()
                expect(page.get_by_role('status').last).to_contain_text('Undid timing')
                restored = selection(root,job)
                assert restored['start'] == 0 and restored['remove_ranges'] == cut
                assert restored['punch_ins'] == [{'start':4.0,'end':5.0,'scale':1.08}]
                # Simulate a second local editor changing the authoritative selection.
                pilot.edit_project(root,job,candidate_id='c01',start=1.0)
                page.get_by_role('button',name='Redo edit').click()
                expect(page.get_by_role('status').last).to_contain_text('changed since history inspection')
                assert selection(root,job)['start'] == 1.0
                expect(page.locator('#details-form [name="start"]')).to_have_value('1')
                expect(page.get_by_role('button',name='Redo edit')).to_be_disabled()
                page.set_viewport_size({'width':390,'height':844})
                overflow = page.evaluate("""() => ({width:document.documentElement.scrollWidth, viewport:innerWidth,
                  items:[...document.querySelectorAll('body *')].map(e=>({tag:e.tagName,id:e.id,cls:String(e.className).slice(0,100),
                    left:Math.round(e.getBoundingClientRect().left),right:Math.round(e.getBoundingClientRect().right),
                    width:Math.round(e.getBoundingClientRect().width),scroll:e.scrollWidth,client:e.clientWidth}))
                    .filter(x=>x.right>innerWidth+1 || x.left < -1 || x.scroll>x.client+2)
                    .sort((a,b)=>b.right-a.right).slice(0,30)})""")
                if overflow["width"] > overflow["viewport"]:
                    print("MOBILE_OVERFLOW", json.dumps(overflow, ensure_ascii=False))
                assert overflow["width"] <= overflow["viewport"]
                if args.screenshots:
                    args.screenshots.mkdir(parents=True,exist_ok=True)
                    page.locator('#timeline-editor').screenshot(path=str(args.screenshots/'timeline-mobile.png'))
                page.reload()
                expect(page.locator('#details-form [name="start"]')).to_have_value('1')
                expect(page.get_by_role('button',name='Redo edit')).to_be_disabled()
                assert not errors, errors
                print('Timeline marking, ripple removal, undo/redo, invalid range, stale state and mobile reload passed')
            finally:
                browser.close()
                server.shutdown()


if __name__ == '__main__':
    main()
