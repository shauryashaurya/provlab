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
    p.on('pageerror',lambda e:(print(e),errors.append(str(e))))
    p.goto(base + '#course')
    p.get_by_text('Code, data and provenance',exact=True).wait_for()
    def shot(name):
        if os.getenv('COURSE_SHOTS'):
            p.screenshot(path=f'test/course-{name}.png')
    def button(text):
        p.get_by_role('button',name=text,exact=True).click()
    def check_panel():
        p.evaluate('() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))')
        assert p.evaluate('''() => {
          const box = document.querySelector('svg.graph').getBoundingClientRect()
          const nodes = Array.from(document.querySelectorAll('svg.graph g.n .shape'), n => n.getBoundingClientRect())
          return nodes.length && nodes.every((n,i) => n.width > 0 && n.left >= box.left-1 && n.top >= box.top-1 &&
            n.right <= box.right+1 && n.bottom <= box.bottom+1 &&
            nodes.slice(i+1).every(o => o.left >= n.right || o.right <= n.left || o.top >= n.bottom || o.bottom <= n.top))
        }'''), p.url
        assert p.evaluate("document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth+1"), p.url
    shot('index')
    p.locator('article').get_by_role('link',name='Plans and executions',exact=True).first.click()
    for n, c in enumerate(courses, 1):
        print('Tutorial', n, c['title'], flush=True)
        p.locator('.toc .part').get_by_text(c['title'],exact=True).wait_for()
        for i, l in enumerate(c['lessons'], 1):
            p.locator('article h2').get_by_text(l['title'],exact=True).wait_for()
            assert p.locator('.toc button.cur').inner_text().endswith(l['title'])
            assert p.locator('svg.graph g.n').count() >= 2
            assert p.locator('svg.graph g.l').count() == len(l['edges'])
            check_panel()
            if i == 1:
                button('Show exercise graph')
                assert p.locator('svg.graph g.l').count() >= 1
                button('Show lesson graph')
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
            opts = p.locator('.predict button')
            opts.nth(1-l['answer']).click()
            assert 'Not quite' in p.locator('.predict .why').inner_text()
            opts.nth(l['answer']).click()
            assert 'Correct.' in p.locator('.predict .why').inner_text()
            p.locator('.pager button').last.click()
    p.get_by_text('124 of 124',exact=False).wait_for()
    p.reload()
    p.get_by_text('124 of 124',exact=False).wait_for()
    p.set_viewport_size({'width':390,'height':844})
    for n in [1,2,4,5,7,11,16]:
        p.goto(base+f'#course/{n}/1')
        p.get_by_role('heading', name=courses[n-1]['lessons'][0]['title'],exact=True).wait_for()
        assert p.evaluate("document.querySelector('main').scrollWidth <= innerWidth")
        if n == 4:
            shot('mobile')
    p.get_by_role('link',name='Discover rewrites',exact=True).click()
    p.set_viewport_size({'width': 1480,'height':920})
    lessons = json.loads(Path('src/lib/discovery/lessons.json').read_text())
    p.goto(base + '#discover')
    p.locator('main textarea[aria-label="Plans and tables"]').wait_for()
    assert p.locator('.ws .split').count() == 2
    for i,l in enumerate(lessons,1):
        print('Discover',i,l['title'])
        p.locator('article h2').get_by_text(l['title'],exact=True).wait_for()
        assert p.locator('.toc button.cur').inner_text().endswith(l['title'])
        assert p.locator('svg.graph g.n').count() >= 2
        check_panel()
        if i in [1,3,10,11,18]:
            p.wait_for_timeout(180)
            shot('discovery-'+str(i))
        if i == 1:
            editor = p.get_by_label('Plans and tables')
            button('Substrait JSON')
            assert 'plans' in json.loads(editor.input_value())
            button('Compact JSON')
            editor.fill('{')
            p.locator('article [role=alert]').wait_for()
            button('Example')
        button(l['options'][1-l['answer']])
        assert 'Not quite' in p.locator('.predict .why').inner_text()
        button(l['options'][l['answer']])
        assert 'Correct.' in p.locator('.predict .why').inner_text()
        if i in [2,3,4,5,6,7,8,9,17]:
            p.get_by_text('Reference query',exact=True).click()
            button('Use reference query')
            button('Check answer')
            p.locator('.ex .correct').wait_for()
        if i == 9:
            button('Row dependent')
            button('Check answer')
            p.locator('.ex .correct').wait_for()
        if i == 10:
            p.get_by_text('Keep the assignment inside the loop.',exact=False).wait_for()
            button('Empty loop')
            p.get_by_text('ZeroDivisionError',exact=True).wait_for()
            button('Invariant')
            p.get_by_text('Both observations agree.',exact=False).wait_for()
        if i in [11,13,18,19]:
            if i in [13,19]:
                button('Duplicate key')
            button('Discover and compare')
            p.locator('.report').wait_for()
            if i in [13,19]:
                p.get_by_text('Removing the join would change 6 rows to 4',exact=False).wait_for()
            if i == 18:
                button('Example')
                button('Discover and compare')
                p.locator('.report').wait_for()
                button('Change projection')
                button('Discover and compare')
                p.get_by_text('Prior join removal',exact=False).wait_for()
            if i == 19:
                p.get_by_text('Snapshot changed',exact=False).first.wait_for()
        if i in [18,19]:
            p.get_by_text('Reference query',exact=True).click()
            button('Use reference query')
            button('Check answer')
            p.locator('.ex .correct').wait_for()
        if i == 20:
            button('No change')
            button('Check predictions')
            p.get_by_text('All matches and actions agree.',exact=True).wait_for()
            button('New case')
            button('Check predictions')
            p.get_by_text('Compare your prediction',exact=False).wait_for()
        if i < 20:
            button('Next lesson')
    p.set_viewport_size({'width':950,'height':780})
    button('Show or hide lessons')
    p.locator('.nav.open .toc button').nth(2).click()
    p.locator('.ws.tablet .nav.open').wait_for(state='hidden')
    assert p.get_by_label('SPARQL query').input_value().find('FILTER NOT EXISTS') >= 0
    p.set_viewport_size({'width':390,'height':844})
    p.get_by_role('tab',name='Graph').click()
    p.locator('svg.graph g.n').first.wait_for()
    shot('phone-graph')
    p.get_by_role('tab',name='Lessons').click()
    p.locator('.toc button').nth(3).click()
    p.locator('.ws[data-tab=main]').wait_for()
    shot('phone-read')
    assert not errors, errors
    b.close()
server.shutdown()
print('Course browser checks passed')
