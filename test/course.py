"""Run against the production build. No external HTTP requests are required."""
import json
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

class Static(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

courses = json.loads(Path('data/course/lessons.json').read_text())
server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Static, directory='dist'))
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{server.server_port}/'
errors = []
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.getenv('CHROME_PATH','/usr/bin/google-chrome'), args=['--no-sandbox'])
    p = b.new_page(viewport={'width': 1480, 'height': 920}, accept_downloads=True)
    p.set_default_timeout(8000)
    p.route('https://**',lambda r:r.abort())
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(base + '#course')
    p.get_by_text('Code, data and provenance',exact=True).wait_for()
    def shot(name):
        if os.getenv('COURSE_SHOTS'):
            p.screenshot(path=f'test/course-{name}.png')
    def button(text):
        p.get_by_role('button',name=text,exact=True).click()
    shot('index')
    p.get_by_text('Start with plans and executions →').click()
    for n, c in enumerate(courses, 1):
        print('Tutorial', n, c['title'], flush=True)
        p.locator('article h2').get_by_text(c['title'],exact=True).wait_for()
        for i, l in enumerate(c['lessons'], 1):
            p.locator('section.reading h3').get_by_text(l['title'],exact=True).wait_for()
            assert p.url.endswith(f'#course/{n}/{i}')
            if i == 1 and n in (1,4,16):
                shot(str(n))
            if i == 1 and n == 6:
                button('Trace affected reports with PROV')
                p.get_by_text('Both traversals identify',exact=False).wait_for()
            if i == 1 and n == 14:
                p.get_by_text('Supply a new pipeline',exact=True).click()
                button('Copy case to editor')
                button('Search this input')
                p.get_by_text('Showing the submitted pipeline.',exact=True).wait_for()
            if i == 1 and n == 7:
                button('Compare four methods')
                p.get_by_text('All four returned the same pairs',exact=False).wait_for()
                p.locator('details.course-details > summary').click()
                button('Use reference query')
                button('Run and check')
                p.get_by_text('Correct on both versions.',exact=True).wait_for()
            if i == 1 and n == 16:
                for t, value in enumerate(['Share','Share','Different filters','Different access scopes','Share',
                                           'Different refresh windows','No cost reduction','Share','Different filters','Share']):
                    p.get_by_label('Decision for orders_' + str(t)).select_option(label=value)
                for k in range(4):
                    p.locator('form input[type=checkbox]').nth(k).check()
                p.get_by_label('p01/0',exact=True).check()
                button('Grade workload')
                p.get_by_text('21 / 21',exact=True).wait_for()
                with p.expect_download() as saved:
                    button('Download assessment and evidence')
                report = json.loads(saved.value.path().read_text())
                assert report['score'] == 21 and len(report['unseen']) == 10
            opts = p.locator('fieldset button')
            opts.nth(1-l['answer']).click()
            assert 'Try again' in p.locator('.feedback').inner_text()
            opts.nth(l['answer']).click()
            assert 'Correct.' in p.locator('.feedback').inner_text()
            p.locator('.step a').last.click()
    p.get_by_text('124 of 124',exact=False).wait_for()
    p.reload()
    p.get_by_text('124 of 124',exact=False).wait_for()
    p.set_viewport_size({'width':390,'height':844})
    for n in [1,2,4,5,7,11,16]:
        p.goto(base+f'#course/{n}/1')
        p.get_by_role('heading', name=courses[n-1]['title'],exact=True).wait_for()
        assert p.evaluate("document.querySelector('main').scrollWidth <= innerWidth")
        if n == 4:
            shot('mobile')
    p.get_by_role('link',name='Discover rewrites',exact=True).click()
    p.get_by_role('button',name='Discover and compare').wait_for()
    assert not errors, errors
    b.close()
server.shutdown()
print('Course browser checks passed')
